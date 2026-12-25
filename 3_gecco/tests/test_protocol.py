import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.error import HTTPError

from backend.data import COHORTS, DAY, Message, load_event, load_events
from backend.experiment import StudySettings, partitions, planned_study_calls, run_study
from backend.metrics import MetricSettings, author_distribution, jsd, reply_wasserstein, subtrees
from backend.openrouter import Completion, ModelSettings, OpenRouter, Usage
from backend.policies import Action, Calibration, GENES, Router, Slot
from backend.simulation import SimulationSettings, replay, rollout
from backend.trace import TraceStore


FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic.json"


class FakeModel:
    settings = ModelSettings()

    def __init__(self, invalid=False):
        self.contexts = []
        self.invalid = invalid

    def decide(self, event, slot, seeds, recent, directed, context, max_text):
        self.contexts.append((recent, context))
        if self.invalid:
            action = Action("reply", "unseen", "That is helpful.")
        elif recent:
            action = Action("reply", recent[0].id, "That is helpful.")
        else:
            action = Action("comment", seeds[0].id, "That is helpful.")
        return Completion(action, Usage(50, 10, 0.00001))


class ProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.events = load_events(FIXTURE)
        cls.calibration = Calibration.fit(cls.events, high_activity=3)
        cls.event = next(event for event in cls.events if event.split == "test")

    def test_adapters_keep_nested_same_second_edges_and_audit_unmatched(self):
        trace = {
            "platform": "x", "event_id": "example", "split": "test", "anchor": 200000,
            "author_keys": {"100": "participant"},
            "seeds": [{"id": "seed", "at": 200000, "actor_key": "source",
                       "text": "Welcome", "language": "en"}],
            "history": [{"actor_key": "participant", "at": 200000, "count": 9}],
        }
        rows = []
        for identifier, parent in (("a", "z"), ("z", "seed"), ("orphan", "missing")):
            rows.append({"id": identifier, "conversation_id": "seed", "created_at": 200000 + DAY,
                         "author_id": "100", "lang": "en", "text": "A note.",
                         "referenced_tweets": [{"type": "quoted", "id": "other"},
                                               {"type": "replied_to", "id": parent}]})
        trace["messages"] = rows
        normalized = load_event(trace, 30)
        self.assertEqual([message.id for message in normalized.day(2)], ["z", "a"])
        self.assertEqual(normalized.audit["unmatched_parent"], 1)
        self.assertEqual(normalized.cohort("participant", 3), "no_history")
        self.assertEqual(normalized.audit["history_outside_lookback"], 1)
        facebook = next(event for event in self.events if event.platform == "facebook")
        self.assertEqual(facebook.day(1)[0].parent, facebook.seeds[0].id)
        self.assertEqual(facebook.day(1)[1].parent, facebook.day(1)[0].id)

    def test_each_router_fills_exact_quota(self):
        for kind in ("uniform", "fixed", "entropy", "evolved", "group_only", "context_only"):
            for calls in range(10):
                router = Router(kind, calls, 9, 5, (2.0,) * len(GENES))
                achieved = sum(router.choose(index, COHORTS[index % 3], (0, 0, 0), 0.0)[0]
                               for index in range(9))
                self.assertEqual((achieved, router.remaining), (calls, 0), (kind, calls))

    def test_feedback_replay_and_conditioned_prompt_do_not_import_observed_posts(self):
        llm = FakeModel()
        settings = SimulationSettings(slots=3)
        day_2 = self.event.anchor + DAY

        class Schedule(Calibration):
            def schedule(self, event, day, n, seed):
                return tuple(Slot(event.anchor + (day - 1) * DAY + index,
                                  f"sim:low:{index}", "low") for index in range(n))

        calibration = Schedule(self.calibration.profiles, self.calibration.templates, 280)
        with TraceStore(":memory:") as store:
            normal = rollout(self.event, calibration, settings, store, seed=9, kind="uniform",
                             calls=3, llm=llm, condition="one_day")
            self.assertEqual(normal.usage["calls"], 3)
            self.assertEqual(normal.usage["failures"], 0)
            self.assertIn(day_2, [row.at for row in llm.contexts[1][0]])
            self.assertEqual(llm.contexts[0][1]["comments"], 2)
            observed_ids = {row.id for row in self.event.observed}
            self.assertTrue(observed_ids.isdisjoint(row.id for feed, _ in llm.contexts for row in feed))

            delayed_llm = FakeModel()
            delayed = rollout(self.event, calibration, settings, store, seed=9, kind="uniform",
                              calls=3, llm=delayed_llm, delay=5)
            normal_warmup = [row for row in normal.public if row.at < day_2]
            self.assertEqual(normal_warmup, [row for row in delayed.public if row.at < day_2])
            self.assertTrue(all(row.at < day_2 for feed, _ in delayed_llm.contexts for row in feed))
            self.assertTrue(all(context is None for _, context in delayed_llm.contexts))

            for result in (normal, delayed):
                checked = replay(store, result.id)
                self.assertTrue(checked["complete"])
                self.assertEqual(checked["decisions"], 6)
                self.assertEqual([Message(**row) for row in checked["public"]], list(result.public))

    def test_invalid_output_spends_a_call_and_uses_the_matched_stochastic_action(self):
        with TraceStore(":memory:") as store:
            settings = SimulationSettings(slots=5)
            reference = rollout(self.event, self.calibration, settings, store, seed=1, kind="abm")
            tested = rollout(self.event, self.calibration, settings, store, seed=1, kind="uniform",
                             calls=3, llm=FakeModel(invalid=True))
            self.assertEqual(tested.public, reference.public)
            self.assertEqual(tested.usage["fallback_reasons"], {"invisible_parent": 3})
            self.assertEqual(replay(store, tested.id)["usage"]["calls"], 3)

    def test_metrics_preserve_authors_time_and_day_2_tree_roots(self):
        authors = {"frequent": {("reply", "support"): 10}, "rare": {("comment", "question"): 1}}
        self.assertEqual(list(author_distribution(authors).values()), [0.5, 0.5])
        self.assertEqual(jsd({0: 1.0}, {1: 1.0}), 1.0)
        self.assertAlmostEqual(reply_wasserstein({0: 1}, {12: 1}), 12 / 23)
        self.assertEqual(reply_wasserstein({0: 1}, {}), 1.0)
        shaped = (
            Message("old-reply", "seed", 0, "new", "day1", "hello"),
            Message("root", "seed", 1, "new", "seed", "hello"),
            Message("nested", "seed", 2, "low", "root", "hello"),
            Message("singleton", "seed", 3, "high", "seed", "hello"),
        )
        self.assertEqual(subtrees(shaped, MetricSettings()), {(0, 0): 1, (1, 1): 1})

    def test_positive_budget_study_counts_search_selection_ablations_and_sweep(self):
        store_settings = SimulationSettings(slots=3)
        metrics = MetricSettings()
        config = StudySettings(1, 5, (17,), (41,), bootstrap_draws=10)
        panels = partitions(self.events, metrics, study=True)
        llm, frozen = FakeModel(), []

        def save(policy):
            frozen.append((len(llm.contexts), policy))

        with TraceStore(":memory:") as store:
            report = run_study(panels, self.calibration, store_settings, metrics, config,
                               store, llm, (0, 1, 3), save)
            self.assertEqual(len(llm.contexts), planned_study_calls(panels, config, (0, 1, 3)))
            self.assertLess(frozen[0][0], len(llm.contexts))
            self.assertIn("uniform", report["effects"])
            starts = [run["evaluations"][0]["genome"] for run in report["search_runs"][:3]]
            self.assertEqual(starts, starts[:1] * 3)
            all_llm = next(row for row in report["budget_sweep"] if row["calls_per_rollout"] == 3)
            self.assertEqual(all_llm["usage"]["calls"], 3 * len(panels["selection"]))
            self.assertEqual(sum(value["calls"] for value in report["costs"].values()), len(llm.contexts))

    def test_openrouter_request_contract_and_failed_call_cost(self):
        event = self.event
        slot = Slot(event.anchor + DAY, "sim:low:0", "low")

        class Opener:
            def __init__(self):
                self.requests = []

            def open(self, request, timeout):
                self.requests.append((request, timeout))
                if len(self.requests) == 2:
                    raise HTTPError(request.full_url, 429, "", {}, io.BytesIO())
                return io.BytesIO(json.dumps({
                    "model": "stub", "provider": "stub",
                    "choices": [{"finish_reason": "stop", "message": {"content": "invalid"}}],
                    "usage": {"prompt_tokens": 15, "completion_tokens": 3, "cost": 0.0001},
                }).encode())

        opener = Opener()
        with TemporaryDirectory() as tmp:
            env = Path(tmp) / ".env"
            env.write_text('export OPENROUTER_API_KEY="test-only-key"\n', encoding="utf-8")
            model = OpenRouter(ModelSettings(max_input_tokens=1024), env, opener)
            first = model.decide(event, slot, event.seeds, (), (), None, 280)
            second = model.decide(event, slot, event.seeds, (), (), None, 280)
        self.assertIsNone(first.action)
        self.assertEqual(first.error, "invalid_action_json")
        self.assertEqual(first.usage.cost, 0.0001)
        self.assertEqual(second.error, "http_429")
        self.assertIsNone(second.usage.cost)
        self.assertEqual(len(opener.requests), 2)
        request, timeout = opener.requests[0]
        payload = json.loads(request.data)
        self.assertEqual(request.get_header("Authorization"), "Bearer test-only-key")
        self.assertEqual(timeout, model.settings.timeout_seconds)
        self.assertEqual(payload["max_tokens"], model.settings.max_output_tokens)
        self.assertEqual(payload["provider"]["only"], ["openai"])
        self.assertFalse(payload["provider"]["allow_fallbacks"])
        size = sum(len(message["content"].encode("utf-8")) for message in payload["messages"])
        self.assertLessEqual(size + 128, model.settings.max_input_tokens)


if __name__ == "__main__":
    unittest.main()
