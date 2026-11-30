import unittest

from character import Character


class CharacterProgressionTests(unittest.TestCase):
    LEVEL_THRESHOLDS = (
        (2, 300),
        (3, 900),
        (4, 2_700),
        (5, 6_500),
        (6, 14_000),
        (7, 23_000),
        (8, 34_000),
        (9, 48_000),
        (10, 64_000),
        (11, 85_000),
        (12, 100_000),
        (13, 120_000),
        (14, 140_000),
        (15, 165_000),
        (16, 195_000),
        (17, 225_000),
        (18, 265_000),
        (19, 305_000),
        (20, 355_000),
    )

    def test_xp_thresholds_enable_manual_level_up_and_set_proficiency(self):
        character = Character("Herói")
        previous_threshold = 0
        for target_level, threshold in self.LEVEL_THRESHOLDS:
            with self.subTest(level=target_level):
                character.gain_experience(threshold - 1 - previous_threshold)
                self.assertEqual(character.level, target_level - 1)
                self.assertFalse(character.can_level_up)

                character.gain_experience(1)

                self.assertEqual(character.level, target_level - 1)
                self.assertTrue(character.can_level_up)
                character.level_up()
                self.assertEqual(character.level, target_level)
                self.assertEqual(
                    character.proficiency_bonus,
                    2 + (target_level - 1) // 4,
                )
                previous_threshold = threshold

    def test_large_award_does_not_level_automatically_and_level_caps_at_20(self):
        character = Character("Herói")

        character.gain_experience(355_000)
        self.assertEqual(character.level, 1)
        self.assertTrue(character.can_level_up)
        for _ in range(19):
            character.level_up()

        self.assertEqual(character.level, 20)
        self.assertEqual(character.proficiency_bonus, 6)
        self.assertFalse(character.can_level_up)


if __name__ == "__main__":
    unittest.main()
