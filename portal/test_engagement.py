"""Polls, surveys and quizzes end to end: authoring, taking part, one go per person, anonymity, results, CSV."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from contenthub.models import Activity, ActivityAnswer, ActivityOption, ActivityParticipation, ActivityQuestion, ActivityResponse
from employees.models import EmployeeProfile

User = get_user_model()
PW = "Engage-Test-Pass-7741-x"


def emp(name):
    u = User.objects.create_user(name, password=PW, email=f"{name}@vishakha.com", first_name=name)
    EmployeeProfile.objects.create(user=u, employee_id=name, company_email=f"{name}@vishakha.com")
    return u


def make(kind="poll", title="Test activity", **kw):
    kw.setdefault("is_published", True); kw.setdefault("approval_status", "approved")
    kw.setdefault("published_at", timezone.now() - timedelta(hours=1))
    a = Activity.objects.create(kind=kind, title=title, **kw)
    return a


def choice(a, text, options, correct=None):
    q = ActivityQuestion.objects.create(activity=a, text=text, qtype="choice", order=a.questions.count())
    for i, o in enumerate(options, 1):
        ActivityOption.objects.create(question=q, text=o, is_correct=(correct == i), order=i)
    return q


class AuthoringTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("engadmin", "a@vishakha.com", PW)
        self.c = Client(); self.c.force_login(self.admin)

    def post(self, kind, correct="", extra=None):
        data = {"title": f"New {kind}", "kind": kind, "results_visibility": "after_vote", "display_order": 0, "save_action": "publish",
                "q-TOTAL_FORMS": 3, "q-INITIAL_FORMS": 0, "q-MIN_NUM_FORMS": 0, "q-MAX_NUM_FORMS": 40,
                "q-0-text": "Favourite fruit?", "q-0-qtype": "choice", "q-0-options_text": "Mango\nApple\nMango\n  \nBanana", "q-0-correct": correct,
                "q-1-text": "Any comment?", "q-1-qtype": "text", "q-1-options_text": "", "q-1-correct": "",
                "q-2-text": "", "q-2-qtype": "choice", "q-2-options_text": "", "q-2-correct": ""}
        data.update(extra or {})
        return self.c.post(reverse("content_manager:new", args=["activities"]), data)

    def test_poll_is_created_with_deduplicated_options_and_blank_questions_ignored(self):
        r = self.post("poll")
        self.assertEqual(r.status_code, 302)
        a = Activity.objects.get()
        self.assertEqual(a.questions.count(), 2)
        self.assertEqual([o.text for o in a.questions.first().options.all()], ["Mango", "Apple", "Banana"])

    def test_quiz_needs_a_right_answer_and_stores_it(self):
        self.assertEqual(self.post("quiz").status_code, 200)                  # missing right answer -> form shown again
        self.assertEqual(Activity.objects.count(), 0)
        r = self.post("quiz", correct="2")
        self.assertEqual(r.status_code, 302)
        q = Activity.objects.get().questions.first()
        self.assertEqual([o.text for o in q.options.all() if o.is_correct], ["Apple"])

    def test_validation_messages(self):
        bad = self.post("poll", extra={"q-0-options_text": "Only one"})
        self.assertContains(bad, "at least two different options")
        none = self.post("poll", extra={"q-0-text": "", "q-1-text": ""})
        self.assertContains(none, "Add at least one question")
        self.assertContains(self.post("quiz", correct="9"), "only 3 options")

    def test_editing_rebuilds_options_and_quiz_cannot_be_anonymous(self):
        self.post("poll")
        a = Activity.objects.get(); q = a.questions.first()
        data = {"title": "Renamed", "kind": "quiz", "anonymous": "on", "results_visibility": "after_vote", "display_order": 0, "save_action": "publish",
                "q-TOTAL_FORMS": 2, "q-INITIAL_FORMS": 2, "q-MIN_NUM_FORMS": 0, "q-MAX_NUM_FORMS": 40,
                "q-0-id": q.pk, "q-0-activity": a.pk, "q-0-text": "Fruit?", "q-0-qtype": "choice", "q-0-options_text": "Kiwi\nPear", "q-0-correct": "1",
                "q-1-id": a.questions.last().pk, "q-1-activity": a.pk, "q-1-text": "Any comment?", "q-1-qtype": "text", "q-1-options_text": "", "q-1-correct": ""}
        r = self.c.post(reverse("content_manager:edit", args=["activities", a.pk]), data)
        self.assertEqual(r.status_code, 302)
        a.refresh_from_db()
        self.assertFalse(a.anonymous)
        self.assertEqual([o.text for o in a.questions.first().options.all()], ["Kiwi", "Pear"])

    def test_questions_lock_once_people_have_answered(self):
        a = make(); choice(a, "Q?", ["A", "B"])
        u = emp("90009901"); c = Client(); c.force_login(u)
        q = a.questions.first()
        c.post(reverse("portal:engage_detail", args=[a.pk]), {f"q{q.pk}": q.options.first().pk})
        page = self.c.get(reverse("content_manager:edit", args=["activities", a.pk])).content.decode()
        self.assertIn("questions are locked", page)


class ParticipationTests(TestCase):
    def setUp(self):
        self.u = emp("90009001"); self.v = emp("90009002")
        self.c = Client(); self.c.force_login(self.u)
        self.d = Client(); self.d.force_login(self.v)

    def answer(self, client, act, picks):
        data = {}
        for q, idx in picks:
            data[f"q{q.pk}"] = q.options.all()[idx].pk if q.qtype == "choice" else idx
        return client.post(reverse("portal:engage_detail", args=[act.pk]), data)

    def test_poll_one_vote_each_and_results_after_voting(self):
        a = make("poll", "Best snack?"); q = choice(a, "Which?", ["Maggie", "Bhel"])
        page = self.c.get("/engage/").content.decode()
        self.assertIn("Best snack?", page)
        self.assertNotIn("%", self.c.get(reverse("portal:engage_detail", args=[a.pk])).content.decode().split("Results so far")[-1][:5] if "Results so far" in self.c.get(reverse("portal:engage_detail", args=[a.pk])).content.decode() else "")
        self.answer(self.c, a, [(q, 0)]); self.answer(self.d, a, [(q, 0)])
        self.answer(self.c, a, [(q, 1)])                                       # a second go is ignored
        self.assertEqual(ActivityParticipation.objects.count(), 2)
        self.assertEqual(ActivityAnswer.objects.filter(question=q, option=q.options.first()).count(), 2)
        detail = self.c.get(reverse("portal:engage_detail", args=[a.pk])).content.decode()
        self.assertIn("Results so far", detail); self.assertIn("100%", detail)

    def test_results_hidden_until_close_when_configured(self):
        a = make("poll", "Hidden results", results_visibility="after_close"); q = choice(a, "Q?", ["A", "B"])
        self.answer(self.c, a, [(q, 0)])
        self.assertNotIn("Results so far", self.c.get(reverse("portal:engage_detail", args=[a.pk])).content.decode())
        Activity.objects.filter(pk=a.pk).update(closes_at=timezone.now() - timedelta(minutes=1))
        self.assertIn("Results so far", self.c.get(reverse("portal:engage_detail", args=[a.pk])).content.decode())

    def test_required_questions_and_wrong_option_ids(self):
        a = make("survey", "Feedback"); q1 = choice(a, "Rate?", ["Good", "Bad"])
        q2 = ActivityQuestion.objects.create(activity=a, text="Why?", qtype="text", order=1)
        r = self.c.post(reverse("portal:engage_detail", args=[a.pk]), {f"q{q2.pk}": "because"})
        self.assertContains(r, "Please choose an answer")
        self.assertEqual(ActivityParticipation.objects.count(), 0)
        other = make("poll", "Other"); oq = choice(other, "Z?", ["Y", "N"])
        r = self.c.post(reverse("portal:engage_detail", args=[a.pk]), {f"q{q1.pk}": oq.options.first().pk})   # option from another poll
        self.assertContains(r, "Please choose an answer")
        self.assertEqual(ActivityAnswer.objects.count(), 0)

    def test_anonymous_survey_keeps_names_out_of_answers(self):
        a = make("survey", "Anon", anonymous=True); q = choice(a, "Happy?", ["Yes", "No"])
        self.answer(self.c, a, [(q, 0)])
        self.assertEqual(ActivityParticipation.objects.get().user, self.u)          # one go each is still enforced
        self.assertIsNone(ActivityResponse.objects.get().user)                      # but the answer is not linked to a name

    def test_quiz_scores_and_shows_right_answers(self):
        a = make("quiz", "Safety quiz"); q1 = choice(a, "Colour of the exit sign?", ["Red", "Green"], correct=2)
        q2 = choice(a, "Call who in a fire?", ["Security", "Nobody"], correct=1)
        self.answer(self.c, a, [(q1, 1), (q2, 1)])
        resp = ActivityResponse.objects.get()
        self.assertEqual((resp.score, resp.max_score), (1, 2))
        page = self.c.get(reverse("portal:engage_detail", args=[a.pk])).content.decode()
        self.assertIn("1 / 2", page); self.assertIn("Right answer: <b>Security</b>", page)

    def test_closed_and_unpublished_cannot_be_answered(self):
        a = make("poll", "Closed", closes_at=timezone.now() - timedelta(minutes=5)); q = choice(a, "Q?", ["A", "B"])
        self.answer(self.c, a, [(q, 0)])
        self.assertEqual(ActivityParticipation.objects.count(), 0)
        b = make("poll", "Draft", is_published=False, approval_status="draft"); bq = choice(b, "Q?", ["A", "B"])
        self.assertEqual(self.answer(self.c, b, [(bq, 0)]).status_code, 404)

    def test_home_nudge_and_nav(self):
        make("poll", "Waiting poll")
        home = self.c.get("/").content.decode()
        self.assertIn("waiting for you", home); self.assertIn("Waiting poll", home)
        self.assertIn(reverse("portal:engage"), home)


class ResultsTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("resadmin", "r@vishakha.com", PW)
        self.ca = Client(); self.ca.force_login(self.admin)
        self.users = [emp(f"9000910{i}") for i in range(3)]

    def take(self, u, act, picks):
        c = Client(); c.force_login(u)
        c.post(reverse("portal:engage_detail", args=[act.pk]), {f"q{q.pk}": q.options.all()[i].pk for q, i in picks})

    def test_quiz_results_list_scores_and_average(self):
        a = make("quiz", "Quiz"); q = choice(a, "Q?", ["Right", "Wrong"], correct=1)
        self.take(self.users[0], a, [(q, 0)]); self.take(self.users[1], a, [(q, 1)])
        page = self.ca.get(reverse("content_manager:activity_results", args=[a.pk])).content.decode()
        self.assertIn("90009100", page); self.assertIn("1 / 1", page); self.assertIn("0 / 1", page); self.assertIn("0.5", page)
        csv = self.ca.get(reverse("content_manager:activity_results", args=[a.pk]) + "?format=csv").content.decode()
        self.assertIn("90009100", csv); self.assertIn("Score", csv)

    def test_anonymous_results_show_counts_but_no_names(self):
        a = make("survey", "Anon", anonymous=True); q = choice(a, "Happy?", ["Yes", "No"])
        for u in self.users[:2]:
            self.take(u, a, [(q, 0)])
        page = self.ca.get(reverse("content_manager:activity_results", args=[a.pk])).content.decode()
        self.assertIn("100%", page); self.assertIn("anonymous", page)
        for u in self.users:
            self.assertNotIn(u.username, page)
        csv = self.ca.get(reverse("content_manager:activity_results", args=[a.pk]) + "?format=csv").content.decode()
        for u in self.users:
            self.assertNotIn(u.username, csv)

    def test_participation_rate_and_permission(self):
        a = make("poll", "Rate"); q = choice(a, "Q?", ["A", "B"])
        self.take(self.users[0], a, [(q, 0)])
        page = self.ca.get(reverse("content_manager:activity_results", args=[a.pk])).content.decode()
        self.assertIn("33%", page)                                                # 1 of 3 active employees
        c = Client(); c.force_login(self.users[1])
        self.assertEqual(c.get(reverse("content_manager:activity_results", args=[a.pk])).status_code, 403)

    def test_csv_injection_is_neutralised(self):
        a = make("survey", "Inject"); q = ActivityQuestion.objects.create(activity=a, text="Comment?", qtype="text")
        c = Client(); c.force_login(self.users[0])
        c.post(reverse("portal:engage_detail", args=[a.pk]), {f"q{q.pk}": "=HYPERLINK(\"http://evil\")"})
        csv = self.ca.get(reverse("content_manager:activity_results", args=[a.pk]) + "?format=csv").content.decode()
        self.assertIn("'=HYPERLINK", csv)
