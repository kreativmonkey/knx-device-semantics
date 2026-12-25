from kds.model import Profile, ProfilesFile


def test_preset_keeps_profile_values_and_order() -> None:
  document = ProfilesFile.model_validate(
    {
      "presets": {
        "scene": {
          "implements": "scene.trigger",
          "title": "Send scene",
          "verification": "inferred",
          "module": "example/key",
          "block": "scene",
        }
      },
      "profiles": [
        {
          "id": "key-2-scene",
          "preset": "scene",
          "scope": 2,
          "set": {"P-2_R-1": 10, "P-1_R-1": 5},
          "prerequisites": [{"param": "P-1_R-2", "in": [1]}],
          "versions": ["10"],
        }
      ],
    }
  )
  assert document.profiles == [
    Profile.model_validate(
      {
        "id": "key-2-scene",
        "implements": "scene.trigger",
        "title": "Send scene",
        "verification": "inferred",
        "scope": {"module": "example/key", "instance": 2},
        "set": [{"param": "P-2_R-1", "value": 10}, {"param": "P-1_R-1", "value": 5}],
        "provides": ["example/key#2/scene"],
        "prerequisites": [{"param": "P-1_R-2", "in": [1]}],
        "versions": ["10"],
      }
    )
  ]
