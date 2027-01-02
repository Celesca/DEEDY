import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.error import HTTPError

from backend.data import COHORTS, DAY, Message, load_event, load_events
from backend.diagnostics import SupportSettings, observed_support, repeatability
from backend.experiment import StudySettings, partitions, planned_study_calls, run_study
from backend.metrics import (
    MetricSettings, audit_coded_sample, author_distribution, blinded_sample, jsd, reply_wasserstein,
    score, subtrees,
)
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
        for kind in ("uniform", "fixed", "entropy", "evolved", "group_only", "context_only",
                     "windowed_rank"):
            for calls in range(10):
                router = Router(kind, calls, 9, 5, (2.0,) * len(GENES))
                achieved = sum(router.choose(index, COHORTS[index % 3], (0, 0, 0), 0.0)[0]
                               for index in range(9))
                self.assertEqual((achieved, router.remaining), (calls, 0), (kind, calls))

    def test_scheduled_and_windowed_placement_replay(self):
        with TraceStore(":memory:") as store:
            for kind, genome in (("scheduled", (3, 21)), ("windowed_rank", (0.0,) * len(GENES))):
                result = rollout(self.event, self.calibration, SimulationSettings(slots=25), store,
                                 kind=kind, calls=2, llm=FakeModel(), seed=17, genome=genome)
                slots = result.routing["call_slots"]
                self.assertEqual(replay(store, result.id)["routing"]["call_slots"], slots)
                if kind == "scheduled":
                    self.assertEqual(slots, [3, 21])
                else:
                    self.assertEqual(len(slots), 2)
                    self.assertLessEqual(slots[0], 8)
                    self.assertGreaterEqual(slots[1], 12)
                    self.assertLessEqual(slots[1], 21)
            with self.assertRaisesRegex(ValueError, "distinct slot indices"):
                Router("scheduled", 2, 25, 17, (3, 3))

    def test_support_counts_reply_roots_cohorts_and_independent_events(self):
        limits = SupportSettings(min_replies=2, min_roots=2, min_cohorts=3, min_test_events=2)
        self.assertTrue(observed_support(self.event, 3, 1, limits)["eligible"])
        self.assertFalse(observed_support(self.event, 3, 2, limits)["eligible"])
        self.assertEqual(len(partitions(self.events, MetricSettings(), study=True, support=limits)["test"]), 4)
        with self.assertRaisesRegex(ValueError, "2 independent events; minimum is 3"):
            partitions(self.events, MetricSettings(), study=True, support=SupportSettings(min_test_events=3))
        with self.assertRaisesRegex(ValueError, "day_2_roots"):
            partitions(self.events, MetricSettings(), study=False, support=SupportSettings(min_roots=3))

    def test_launch_day_routing_scoring_and_replay(self):
        settings = SimulationSettings(slots=3, warmup_days=0)
        with TraceStore(":memory:") as store:
            result = rollout(self.event, self.calibration, settings, store,
                             kind="uniform", calls=2, llm=FakeModel(), seed=17)
            checked = replay(store, result.id)
            self.assertTrue(checked["complete"])
            self.assertEqual(checked["decisions"], 3)
            self.assertEqual(checked["usage"]["calls"], 2)
            self.assertEqual(checked["routing"], result.routing)
            self.assertIn("day_1_slots_with_reply_target", result.routing)
            with self.assertRaisesRegex(ValueError, "requires scoring day two"):
                rollout(self.event, self.calibration, settings, store, kind="uniform",
                        calls=2, llm=FakeModel(), seed=17, condition="one_day")

        launch_metrics = score(self.event, result, MetricSettings(), day=settings.scored_day)
        self.assertEqual(sum(count["observed"] for count in launch_metrics["counts"].values()),
                         len(self.event.day(1)))
        self.assertEqual(sum(count["simulated"] for count in launch_metrics["counts"].values()),
                         len(result.public))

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
                self.assertEqual(checked["routing"], result.routing)

    def test_one_informative_call_changes_reply_chain_and_coding_keeps_source_private(self):
        class ScriptedCalibration:
            max_text = 280

            def schedule(self, event, day, n, seed):
                return tuple(Slot(event.anchor + (day - 1) * DAY + offset, f"sim:{cohort}", cohort)
                             for offset, cohort in enumerate(("high", "low", "no_history")))

            def distribution(self, platform, day, cohort, seeds, recent, directed_count):
                return (0, 0, 1) if recent else (1, 0, 0)

            def act(self, platform, cohort, probabilities, seeds, recent, rng):
                return Action("reply", recent[0].id, "I agree.") if recent else Action()

        class ScriptedModel(FakeModel):
            def decide(self, event, slot, seeds, recent, directed, context, max_text):
                action = Action("comment", seeds[0].id, "What do you think?") if slot.cohort == "high" else Action()
                return Completion(action, Usage(50, 10, 0.00001))

        def run(store, biases, delay=0):
            return rollout(self.event, ScriptedCalibration(), SimulationSettings(slots=3), store, seed=1,
                           kind="evolved", genome=(*biases, *([0.0] * 7)), calls=1,
                           delay=delay, llm=ScriptedModel())

        with TraceStore(":memory:") as store:
            early = run(store, (-2, -2, 2))
            late = run(store, (2, -2, -2))
            delayed = run(store, (-2, -2, 2), delay=5)
            self.assertEqual([row.parent for row in early.public[1:]], [row.id for row in early.public[:-1]])
            self.assertEqual(len(early.public), 3)
            self.assertEqual(len(late.public), 0)
            self.assertEqual(len(delayed.public), 1)
            self.assertEqual(early.routing["call_slots"], [0])
            self.assertEqual(early.routing["day_2_slots_with_reply_target"], 2)
            self.assertEqual(late.routing["call_slots"], [2])
            self.assertEqual(late.routing["forced_calls"], 1)
            self.assertEqual(delayed.routing["day_2_slots_with_reply_target"], 0)
            replayed = replay(store, early.id, include_message_provenance=True)

        items, provenance = blinded_sample([self.event], [replayed], 3, 4, balance_sources=True)
        self.assertTrue(all("source" not in item for item in items))
        for item in items:
            item["coder_1"] = item["coder_2"] = "other"
        result = audit_coded_sample(items[::-1], provenance)
        self.assertEqual(set(result["by_source"]), {"observed", "abm", "llm"})
        self.assertEqual(result["by_platform"][self.event.platform]["items"], 3)
        items[0]["text"] += " Modified."
        with self.assertRaisesRegex(ValueError, "differs from its provenance"):
            audit_coded_sample(items, provenance)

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
            self.assertEqual(all_llm["routing"]["forced_call_share"], 1.0)
            for search_run in report["search_runs"]:
                self.assertGreaterEqual(search_run["allocation_diversity"]["distinct_call_patterns"], 1)
            self.assertEqual(sum(value["calls"] for value in report["costs"].values()), len(llm.contexts))

    def test_repeatability_compares_fixed_seeds_and_reports_between_seed_spread(self):
        def panel(first, second):
            return {"candidate": "uniform", "calls_per_rollout": 1, "rows": [
                {"platform": "x", "event_id": "topic", "seed": seed, "fitness": value,
                 "group_loss": value, "system_loss": value}
                for seed, value in ((1, first), (2, second))
            ]}

        output, = repeatability([panel(0.0, 0.5), panel(0.0, 1.0)])
        scores = output["traces"][0]["scores"]["fitness"]
        self.assertEqual(scores["mean"], 0.375)
        self.assertEqual(scores["within_seed_sd"][1], 0)
        self.assertGreater(scores["within_seed_sd"][2], 0)
        self.assertGreater(scores["between_seed_means_sd"], 0)

    def test_optional_budget_sweep_has_a_zero_usage_ledger_when_skipped(self):
        metrics = MetricSettings()
        panels = partitions(self.events, metrics, study=True)
        settings = StudySettings(0, 5, (17,), (41,), bootstrap_draws=2)
        with TraceStore(":memory:") as store:
            report = run_study(panels, self.calibration, SimulationSettings(slots=3), metrics,
                               settings, store, None, (), lambda _: None)
        self.assertEqual(sum(row["calls"] for row in report["costs"].values()), 0)
        self.assertEqual(report["costs"]["budget_sweep"]["known_cost"], 0)
        self.assertEqual(report["costs"]["budget_sweep"]["fallback_reasons"], {})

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
            optional = OpenRouter(ModelSettings(temperature=None, reasoning_effort="minimal",
                                                system_suffix=" Use the supplied parent alias."),
                                  env, opener)
            optional.decide(event, slot, event.seeds, (), (), None, 280)
        self.assertIsNone(first.action)
        self.assertEqual(first.error, "invalid_action_json")
        self.assertEqual(first.usage.cost, 0.0001)
        self.assertEqual(second.error, "http_429")
        self.assertIsNone(second.usage.cost)
        self.assertEqual(len(opener.requests), 3)
        request, timeout = opener.requests[0]
        payload = json.loads(request.data)
        self.assertEqual(request.get_header("Authorization"), "Bearer test-only-key")
        self.assertEqual(timeout, model.settings.timeout_seconds)
        self.assertEqual(payload["max_tokens"], model.settings.max_output_tokens)
        self.assertEqual(payload["temperature"], 0)
        self.assertNotIn("reasoning", payload)
        self.assertEqual(payload["provider"]["only"], ["openai"])
        self.assertFalse(payload["provider"]["allow_fallbacks"])
        size = sum(len(message["content"].encode("utf-8")) for message in payload["messages"])
        self.assertLessEqual(size + 128, model.settings.max_input_tokens)
        optional_payload = json.loads(opener.requests[2][0].data)
        self.assertNotIn("temperature", optional_payload)
        self.assertEqual(optional_payload["reasoning"], {"effort": "minimal"})
        self.assertTrue(optional_payload["messages"][0]["content"].endswith(" Use the supplied parent alias."))


if __name__ == "__main__":
    unittest.main()
