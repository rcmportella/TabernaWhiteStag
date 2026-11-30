import unittest

from character import Character
from effects import Condition
from game_context import GameContext
from party import Party
from quests import QUEST_CATALOG, QuestJournal


class QuestRewardTests(unittest.TestCase):
    EXPECTED_REWARDS = {
        "edrick_cellar": 200,
        "mere_haunting": 500,
        "silver_scepter": 1000,
        "marten_magic_items": 300,
        "grick_surprise": 200,
    }

    def setUp(self):
        self.hero = Character("Herói")
        self.ally = Character("Aliado")
        self.third_member = Character("Terceiro")
        self.dead = Character("Morto")
        self.dead._die()
        self.party = Party(self.hero)
        self.party.members.extend((self.ally, self.third_member, self.dead))

        self.context = GameContext.__new__(GameContext)
        self.context.party = self.party
        self.context.quests = QuestJournal()

    def test_rewards_are_divided_among_living_party_members(self):
        self.context.accept_quest("edrick_cellar")
        self.context.complete_quest("edrick_cellar")

        self.assertEqual(self.hero.experience, 67)
        self.assertEqual(self.ally.experience, 67)
        self.assertEqual(self.third_member.experience, 66)
        self.assertEqual(self.dead.experience, 0)
        self.assertTrue(self.dead.conditions & Condition.DEAD)

    def test_each_quest_awards_its_configured_reward_once(self):
        self.assertEqual(
            {
                quest_id: quest.experience_reward
                for quest_id, quest in QUEST_CATALOG.items()
            },
            self.EXPECTED_REWARDS,
        )
        initial_experience = {
            member: member.experience
            for member in (self.hero, self.ally, self.third_member)
        }
        for quest_id, definition in QUEST_CATALOG.items():
            self.context.accept_quest(quest_id)
            self.context.complete_quest(quest_id)
            self.context.complete_quest(quest_id)

        awarded = sum(
            member.experience - initial_experience[member]
            for member in (self.hero, self.ally, self.third_member)
        )
        self.assertEqual(
            awarded,
            sum(self.EXPECTED_REWARDS.values()),
        )

    def test_distribution_assigns_remainder_without_awarding_to_dead(self):
        self.context.accept_quest("mere_haunting")
        self.context.complete_quest("mere_haunting")

        self.assertEqual(self.hero.experience, 167)
        self.assertEqual(self.ally.experience, 167)
        self.assertEqual(self.third_member.experience, 166)
        self.assertEqual(self.dead.experience, 0)


if __name__ == "__main__":
    unittest.main()
