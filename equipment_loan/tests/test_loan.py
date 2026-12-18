from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user
from odoo.tools.safe_eval import safe_eval


@tagged("post_install", "-at_install")
class TestEquipmentLoan(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.context_today(cls.env.user)
        cls.laptop = cls.env["equipment.loan.item"].create(
            {"name": "Test laptop", "code": "T-001", "category": "laptop"}
        )
        cls.phone = cls.env["equipment.loan.item"].create({"name": "Test phone"})
        cls.laura = cls.env["hr.employee"].create({"name": "Laura Test"})
        cls.marc = cls.env["hr.employee"].create({"name": "Marc Test"})

    def _loan(self, item=None, employee=None, out=0, due=7, lend=True):
        loan = self.env["equipment.loan"].create(
            {
                "item_id": (item or self.laptop).id,
                "employee_id": (employee or self.laura).id,
                "date_out": self.today + timedelta(days=out),
                "date_due": self.today + timedelta(days=due),
            }
        )
        if lend:
            loan.action_lend()
        return loan

    def test_reference_sequence(self):
        loan = self._loan(lend=False)
        self.assertTrue(loan.name.startswith("LOAN/"), loan.name)

    def test_lend_marks_item_as_lent(self):
        self.assertFalse(self.laptop.is_lent)
        loan = self._loan()
        self.assertEqual(loan.state, "lent")
        self.assertTrue(self.laptop.is_lent)
        self.assertEqual(self.laptop.current_employee_id, self.laura)

    def test_cannot_lend_same_item_twice(self):
        self._loan()
        with self.assertRaises(ValidationError):
            self._loan(employee=self.marc)

    def test_return_frees_the_item(self):
        loan = self._loan()
        loan.action_return()
        self.assertEqual(loan.state, "returned")
        self.assertEqual(loan.date_return, self.today)
        self.assertFalse(self.laptop.is_lent)
        # and it can be lent again
        self._loan(employee=self.marc)
        self.assertEqual(self.laptop.current_employee_id, self.marc)

    def test_state_guards(self):
        loan = self._loan()
        with self.assertRaises(UserError):
            loan.action_lend()
        loan.action_return()
        with self.assertRaises(UserError):
            loan.action_return()

    def test_due_date_cannot_be_before_loan_date(self):
        with self.assertRaises(ValidationError):
            self._loan(out=5, due=1, lend=False)

    def test_only_draft_loans_can_be_deleted(self):
        draft = self._loan(item=self.phone, lend=False)
        draft.unlink()
        loan = self._loan()
        with self.assertRaises(UserError):
            loan.unlink()

    def test_overdue_computation_and_search(self):
        late = self._loan(out=-10, due=-2)
        on_time = self._loan(item=self.phone, due=5)
        self.assertTrue(late.is_overdue)
        self.assertEqual(late.days_overdue, 2)
        self.assertFalse(on_time.is_overdue)
        Loan = self.env["equipment.loan"]
        ids = [late.id, on_time.id]
        self.assertEqual(
            Loan.search([("id", "in", ids), ("is_overdue", "=", True)]), late
        )
        self.assertEqual(
            Loan.search([("id", "in", ids), ("is_overdue", "=", False)]), on_time
        )
        late.action_return()
        self.assertFalse(late.is_overdue)

    def test_cron_schedules_one_activity_per_overdue_loan(self):
        late = self._loan(out=-10, due=-2)
        on_time = self._loan(item=self.phone, due=5)
        Loan = self.env["equipment.loan"]
        Loan._cron_notify_overdue()
        Loan._cron_notify_overdue()  # running twice must not duplicate
        self.assertEqual(len(late.activity_ids), 1)
        self.assertFalse(on_time.activity_ids)
        late.action_return()
        self.assertFalse(late.activity_ids, "returning closes the reminder")

    def test_access_rights(self):
        outsider = new_test_user(self.env, login="loan_outsider", groups="base.group_user")
        user = new_test_user(
            self.env, login="loan_user", groups="equipment_loan.group_user"
        )
        loan = self._loan()
        with self.assertRaises(AccessError):
            loan.with_user(outsider).read(["name"])
        self.assertTrue(loan.with_user(user).read(["name"]))
        with self.assertRaises(AccessError):
            self.laptop.with_user(user).write({"name": "Renamed"})

    # ------------------------------------------------------------------
    # Equipment status
    # ------------------------------------------------------------------
    def test_new_equipment_is_in_service(self):
        self.assertEqual(self.laptop.state, "available")

    def test_equipment_in_maintenance_cannot_be_lent(self):
        self.laptop.action_set_maintenance()
        self.assertEqual(self.laptop.state, "maintenance")
        with self.assertRaises(ValidationError):
            self._loan()

    def test_retired_equipment_cannot_be_lent(self):
        self.laptop.action_retire()
        with self.assertRaises(ValidationError):
            self._loan()

    def test_back_in_service_can_be_lent_again(self):
        self.laptop.action_set_maintenance()
        self.laptop.action_set_available()
        loan = self._loan()
        self.assertEqual(loan.state, "lent")

    def test_lent_equipment_cannot_change_status(self):
        self._loan()
        with self.assertRaises(ValidationError):
            self.laptop.action_set_maintenance()

    def test_status_change_is_logged(self):
        # Odoo's test base class switches tracking off; switch it on for this one
        Item = self.env["equipment.loan.item"].with_context(
            tracking_disable=False, mail_notrack=False
        )
        item = Item.create({"name": "Tracked laptop"})
        self.env.cr.precommit.run()  # settles the creation, like a real commit
        item.action_set_maintenance()
        self.env.cr.precommit.run()  # tracking is posted just before commit
        self.assertTrue(
            item.message_ids.tracking_value_ids,
            "the status change must appear in the chatter",
        )

    # ------------------------------------------------------------------
    # "My equipment": employees only see their own loans
    # ------------------------------------------------------------------
    def _employee_user(self, login, employee_name):
        user = new_test_user(self.env, login=login, groups="base.group_user")
        employee = self.env["hr.employee"].create(
            {"name": employee_name, "user_id": user.id}
        )
        return user, employee

    def test_employee_sees_only_own_loans(self):
        user, employee = self._employee_user("loan_emp_1", "Emp One")
        mine = self._loan(item=self.laptop, employee=employee)
        other = self._loan(item=self.phone, employee=self.marc)
        Loan = self.env["equipment.loan"].with_user(user)
        self.assertEqual(Loan.search([("id", "in", (mine | other).ids)]), mine)
        self.assertTrue(mine.with_user(user).read(["name"]))
        with self.assertRaises(AccessError):
            other.with_user(user).read(["name"])

    def test_employee_cannot_modify_loans(self):
        user, employee = self._employee_user("loan_emp_2", "Emp Two")
        mine = self._loan(employee=employee)
        with self.assertRaises(AccessError):
            mine.with_user(user).write({"date_due": self.today + timedelta(days=30)})
        with self.assertRaises(AccessError):
            mine.with_user(user).action_return()

    def test_loans_team_sees_everything(self):
        team = new_test_user(
            self.env, login="loan_team", groups="equipment_loan.group_user"
        )
        a = self._loan()
        b = self._loan(item=self.phone, employee=self.marc)
        found = self.env["equipment.loan"].with_user(team).search(
            [("id", "in", (a | b).ids)]
        )
        self.assertEqual(found, a | b)

    def test_roles_have_their_own_category(self):
        category = self.env.ref("equipment_loan.module_category_equipment_loan")
        for xmlid in ("group_user", "group_manager"):
            group = self.env.ref("equipment_loan." + xmlid)
            self.assertEqual(group.category_id, category)

    def test_my_equipment_menu_only_lists_my_own_loans(self):
        """Even the loans team sees only their own loans under "My Equipment"."""
        team, employee = self._employee_user("loan_team_emp", "Team Member")
        team.write({"groups_id": [(4, self.env.ref("equipment_loan.group_user").id)]})
        mine = self._loan(item=self.laptop, employee=employee)
        other = self._loan(item=self.phone, employee=self.marc)
        action = self.env.ref("equipment_loan.action_equipment_loan_mine").sudo()
        domain = safe_eval(action.domain, {"uid": team.id})
        found = self.env["equipment.loan"].with_user(team).search(domain)
        self.assertEqual(found, mine)
        self.assertNotIn(other, found)
