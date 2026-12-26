import csv
import json

from archive.MiroFish_App.backend.app.services.oasis_profile_generator import (
    OasisAgentProfile,
    OasisProfileGenerator,
    _coerce_to_str,
    _coerce_to_str_list,
)


def test_text_coercion_handles_none_nested_objects_and_lists():
    assert _coerce_to_str(None) == ""
    assert _coerce_to_str({"text": {"value": "中文"}}) == "中文"
    assert _coerce_to_str([None, {"description": "alpha"}, ["beta"]]) == "alpha, beta"
    assert _coerce_to_str({"unexpected": None}) == '{"unexpected": null}'


def test_list_coercion_flattens_nested_values_and_drops_missing_items():
    assert _coerce_to_str_list(
        ["AI", ["policy", None], {"name": "society"}, 4]
    ) == ["AI", "policy", "society", "4"]
    assert _coerce_to_str_list(None) == []


def test_profile_construction_is_the_single_normalization_boundary():
    profile = OasisAgentProfile(
        user_id=1,
        user_name="agent",
        name="Agent Name",
        bio=None,
        persona={"text": {"value": "详细人设"}},
        gender=["female"],
        mbti={"value": "INTJ"},
        country={"name": "中国"},
        profession={"description": "研究员"},
        interested_topics=["AI", ["政策", None], {"name": "社会"}],
    )

    assert profile.bio == "Agent Name"
    assert profile.persona == "详细人设"
    assert profile.gender == "female"
    assert profile.mbti == "INTJ"
    assert profile.country == "中国"
    assert profile.profession == "研究员"
    assert profile.interested_topics == ["AI", "政策", "社会"]
    assert "None" not in json.dumps(profile.to_dict(), ensure_ascii=False)


def test_normalized_profile_serializes_to_twitter_and_reddit(tmp_path):
    profile = OasisAgentProfile(
        user_id=1,
        user_name="agent",
        name="Agent Name",
        bio={"summary": "公开简介"},
        persona=["详细", "人设"],
        mbti={"text": "ENFP"},
        interested_topics=["AI", ["政策"]],
    )
    generator = object.__new__(OasisProfileGenerator)
    twitter_path = tmp_path / "twitter_profiles.csv"
    reddit_path = tmp_path / "reddit_profiles.json"

    generator._save_twitter_csv([profile], str(twitter_path))
    generator._save_reddit_json([profile], str(reddit_path))

    with twitter_path.open(encoding="utf-8") as handle:
        twitter = next(csv.DictReader(handle))
    reddit = json.loads(reddit_path.read_text(encoding="utf-8"))[0]

    assert twitter["description"] == "公开简介"
    # user_char = bio + persona，后面追加人口统计信息。
    # OASIS 的 Twitter CSV 只有五列，user_char 是 age/gender/region/profession
    # 等字段唯一能进入LLM系统提示的通道，因此这里必须携带这些信息。
    assert twitter["user_char"].startswith("公开简介 详细, 人设")
    assert "MBTI ENFP" in twitter["user_char"]
    assert reddit["bio"] == "公开简介"
    assert reddit["persona"] == "详细, 人设"
    assert reddit["mbti"] == "ENFP"
    assert reddit["interested_topics"] == ["AI", "政策"]
