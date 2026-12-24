import unittest
from scene_planner import validate

class ScenePlanTests(unittest.TestCase):
    def test_distinct_scenes(self):
        plan={"shots":[
            {"environment":"village","action":"walk","camera":"wide","characters":["villager"],"duration":4},
            {"environment":"forest","action":"run","camera":"tracking","characters":["explorer"],"duration":5},
            {"environment":"castle","action":"point","camera":"crane","characters":["ruler","soldier"],"duration":4},
        ]}
        self.assertEqual(len(validate(plan)["shots"]),3)

    def test_reject_repeated_environment(self):
        shot={"environment":"village","action":"walk","camera":"wide","characters":["villager"],"duration":4}
        with self.assertRaises(ValueError):
            validate({"shots":[shot.copy() for _ in range(3)]})

    def test_reject_unknown_role(self):
        plan={"shots":[
            {"environment":"village","action":"walk","camera":"wide","characters":["unknown"],"duration":4},
            {"environment":"forest","action":"run","camera":"tracking","characters":["explorer"],"duration":4},
            {"environment":"castle","action":"point","camera":"crane","characters":["ruler"],"duration":4}
        ]}
        with self.assertRaises(ValueError):
            validate(plan)

if __name__=="__main__":
    unittest.main()
