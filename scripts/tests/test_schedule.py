"""The scheduling table, replayed from reviews, including the exam clamp."""

import datetime as dt
import unittest

from support import study

D = dt.date


def revs(*pairs):
    return [{"_date": D.fromisoformat(d), "grade": g} for d, g in pairs]


def exams(*specs):
    return [study.Exam({"id": i, "date": d, "topics": t}, n) for n, (i, d, t) in enumerate(specs)]


def run(pairs, topic="renal", ex=()):
    return study.replay(topic, revs(*pairs), list(ex))


class GoodSequence(unittest.TestCase):
    def test_good_intervals_1_3_then_times_ease(self):
        s = run([("2026-01-01", "good")])
        self.assertEqual((s["interval"], s["reps"], s["due"]), (1, 1, D(2026, 1, 2)))
        s = run([("2026-01-01", "good"), ("2026-01-02", "good")])
        self.assertEqual((s["interval"], s["reps"], s["due"]), (3, 2, D(2026, 1, 5)))
        s = run([("2026-01-01", "good"), ("2026-01-02", "good"), ("2026-01-05", "good")])
        self.assertEqual(s["interval"], 8)  # round(3 * 2.5 = 7.5) half up
        self.assertEqual(s["due"], D(2026, 1, 13))
        s = run([("2026-01-01", "good"), ("2026-01-02", "good"), ("2026-01-05", "good"), ("2026-01-13", "good")])
        self.assertEqual((s["interval"], s["due"], s["ease"]), (20, D(2026, 2, 2), 2.5))

    def test_reviews_replayed_in_date_order(self):
        s = run([("2026-01-05", "good"), ("2026-01-01", "good"), ("2026-01-02", "good")])
        self.assertEqual((s["interval"], s["due"]), (8, D(2026, 1, 13)))


class Again(unittest.TestCase):
    def test_again_resets_reps_and_lowers_ease(self):
        s = run([("2026-01-01", "good"), ("2026-01-02", "good"), ("2026-01-05", "good"), ("2026-01-13", "again")])
        self.assertEqual((s["interval"], s["reps"], s["lapses"], s["ease"]), (1, 0, 1, 2.3))
        self.assertEqual(s["due"], D(2026, 1, 14))

    def test_after_again_good_restarts_at_1_then_3(self):
        s = run([("2026-01-01", "again"), ("2026-01-02", "good")])
        self.assertEqual((s["interval"], s["reps"]), (1, 1))
        s = run([("2026-01-01", "again"), ("2026-01-02", "good"), ("2026-01-03", "good"), ("2026-01-06", "good")])
        self.assertEqual(s["interval"], 7)  # round(3 * 2.3 = 6.9)

    def test_ease_floor(self):
        s = run([("2026-01-%02d" % d, "again") for d in range(1, 12)])
        self.assertEqual((s["ease"], s["lapses"]), (1.3, 11))


class Hard(unittest.TestCase):
    def test_hard_from_new_is_1(self):
        s = run([("2026-01-01", "hard")])
        self.assertEqual((s["interval"], s["reps"], s["ease"]), (1, 1, 2.35))

    def test_hard_grows_by_1_2(self):
        s = run([("2026-01-01", "good"), ("2026-01-02", "good"), ("2026-01-05", "good"), ("2026-01-13", "hard")])
        self.assertEqual((s["interval"], s["ease"], s["due"]), (10, 2.35, D(2026, 1, 23)))  # round(9.6)

    def test_hard_on_interval_1_stays_1(self):
        s = run([("2026-01-01", "good"), ("2026-01-02", "hard")])
        self.assertEqual(s["interval"], 1)


class Easy(unittest.TestCase):
    def test_easy_sequence(self):
        s = run([("2026-01-01", "easy")])
        self.assertEqual((s["interval"], s["ease"]), (3, 2.65))
        s = run([("2026-01-01", "easy"), ("2026-01-04", "easy")])
        self.assertEqual((s["interval"], s["ease"]), (7, 2.8))
        s = run([("2026-01-01", "easy"), ("2026-01-04", "easy"), ("2026-01-11", "easy")])
        self.assertEqual((s["interval"], s["ease"], s["due"]), (25, 2.95, D(2026, 2, 5)))  # round(7*2.8*1.3=25.48)

    def test_rounding_is_half_up(self):
        self.assertEqual(study.round_half_up(12.5), 13)
        self.assertEqual(study.round_half_up(7.5), 8)
        self.assertEqual(study.round_half_up(6.49), 6)


class ExamClamp(unittest.TestCase):
    THREE_GOODS = [("2026-01-01", "good"), ("2026-01-02", "good"), ("2026-01-05", "good")]

    def test_due_clamped_to_day_before_exam(self):
        s = run(self.THREE_GOODS, ex=exams(("renal-block", "2026-01-10", ["renal"])))
        self.assertEqual(s["due"], D(2026, 1, 9))
        self.assertEqual(s["interval"], 8)  # the interval itself is not shortened

    def test_other_topics_not_clamped(self):
        s = run(self.THREE_GOODS, topic="cardio", ex=exams(("renal-block", "2026-01-10", ["renal"])))
        self.assertEqual(s["due"], D(2026, 1, 13))

    def test_clamp_lifts_after_exam(self):
        ex = exams(("renal-block", "2026-01-10", ["renal"]))
        s = run(self.THREE_GOODS + [("2026-01-11", "good")], ex=ex)
        self.assertEqual((s["interval"], s["due"]), (20, D(2026, 1, 31)))

    def test_review_on_exam_day_is_not_clamped_by_it(self):
        ex = exams(("renal-block", "2026-01-10", ["renal"]))
        s = run(self.THREE_GOODS + [("2026-01-10", "good")], ex=ex)
        self.assertEqual(s["due"], D(2026, 1, 30))

    def test_nearest_exam_wins(self):
        ex = exams(("final", "2026-03-01", ["renal"]), ("block", "2026-01-10", ["renal"]))
        s = run(self.THREE_GOODS, ex=ex)
        self.assertEqual(s["due"], D(2026, 1, 9))
        s = run(self.THREE_GOODS + [("2026-01-11", "good"), ("2026-01-31", "good")], ex=ex)
        # interval round(20 * 2.5) = 50 from 01-31 is 03-22; capped by the final on 03-01
        self.assertEqual((s["interval"], s["due"]), (50, D(2026, 2, 28)))

    def test_review_on_exam_eve_is_due_same_day(self):
        ex = exams(("renal-block", "2026-01-10", ["renal"]))
        s = run([("2026-01-09", "easy")], ex=ex)
        self.assertEqual(s["due"], D(2026, 1, 9))


if __name__ == "__main__":
    unittest.main()
