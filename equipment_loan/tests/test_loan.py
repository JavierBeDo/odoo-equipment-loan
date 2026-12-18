from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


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
