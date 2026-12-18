from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class EquipmentLoan(models.Model):
    _name = "equipment.loan"
    _description = "Equipment Loan"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_due desc, id desc"

    name = fields.Char(
        string="Reference",
        required=True,
        copy=False,
        readonly=True,
        default="New",
    )
    item_id = fields.Many2one(
        "equipment.loan.item",
        string="Equipment",
        required=True,
        ondelete="restrict",
        index=True,
        tracking=True,
    )
    employee_id = fields.Many2one(
        "hr.employee",
        string="Employee",
        required=True,
        ondelete="restrict",
        index=True,
        tracking=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Responsible",
        default=lambda self: self.env.user,
        tracking=True,
    )
    date_out = fields.Date(
        string="Lent On",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    date_due = fields.Date(string="Due Back On", required=True, tracking=True)
    date_return = fields.Date(string="Returned On", readonly=True, copy=False)
    state = fields.Selection(
        [("draft", "Draft"), ("lent", "Lent"), ("returned", "Returned")],
        default="draft",
        required=True,
        copy=False,
        tracking=True,
    )
    notes = fields.Text()
    is_overdue = fields.Boolean(
        compute="_compute_is_overdue", search="_search_is_overdue"
    )
    days_overdue = fields.Integer(string="Days Late", compute="_compute_is_overdue")

    # ------------------------------------------------------------------
    # Computes and constraints
    # ------------------------------------------------------------------
    @api.depends("state", "date_due")
    def _compute_is_overdue(self):
        today = fields.Date.context_today(self)
        for loan in self:
            overdue = (
                loan.state == "lent" and bool(loan.date_due) and loan.date_due < today
            )
            loan.is_overdue = overdue
            loan.days_overdue = (today - loan.date_due).days if overdue else 0

    def _search_is_overdue(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            raise NotImplementedError(self.env._("Unsupported search on Overdue."))
        today = fields.Date.context_today(self)
        if (operator == "=") == value:
            return [("state", "=", "lent"), ("date_due", "<", today)]
        return ["|", ("state", "!=", "lent"), ("date_due", ">=", today)]

    @api.constrains("date_out", "date_due")
    def _check_dates(self):
        for loan in self:
            if loan.date_due and loan.date_out and loan.date_due < loan.date_out:
                raise ValidationError(
                    self.env._("The due date cannot be before the loan date.")
                )

    @api.constrains("item_id", "state")
    def _check_item_available(self):
        for loan in self.filtered(lambda l: l.state == "lent"):
            if loan.item_id.state != "available":
                raise ValidationError(
                    self.env._(
                        "%(item)s cannot be lent: its status is %(status)s.",
                        item=loan.item_id.display_name,
                        status=dict(loan.item_id._fields["state"].selection)[
                            loan.item_id.state
                        ],
                    )
                )
            other = self.search(
                [
                    ("item_id", "=", loan.item_id.id),
                    ("state", "=", "lent"),
                    ("id", "!=", loan.id),
                ],
                limit=1,
            )
            if other:
                raise ValidationError(
                    self.env._(
                        "%(item)s is already lent to %(employee)s (%(loan)s).",
                        item=loan.item_id.display_name,
                        employee=other.employee_id.display_name,
                        loan=other.name,
                    )
                )

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name") in (None, False, "New"):
                vals["name"] = (
                    self.env["ir.sequence"].next_by_code("equipment.loan") or "New"
                )
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(loan.state != "draft" for loan in self):
            raise UserError(self.env._("Only draft loans can be deleted."))

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_lend(self):
        for loan in self:
            if loan.state != "draft":
                raise UserError(self.env._("Only draft loans can be lent."))
        self.write({"state": "lent"})

    def action_return(self):
        for loan in self:
            if loan.state != "lent":
                raise UserError(self.env._("Only lent equipment can be returned."))
        self.write(
            {"state": "returned", "date_return": fields.Date.context_today(self)}
        )
        self.activity_feedback(
            ["equipment_loan.mail_activity_type_overdue"],
            feedback=self.env._("Equipment returned."),
        )

    # ------------------------------------------------------------------
    # Cron
    # ------------------------------------------------------------------
    @api.model
    def _cron_notify_overdue(self):
        """Schedule one 'overdue' to-do per overdue loan, never twice."""
        activity_type = self.env.ref("equipment_loan.mail_activity_type_overdue")
        for loan in self.search([("is_overdue", "=", True)]):
            if loan.activity_ids.filtered(
                lambda a: a.activity_type_id == activity_type
            ):
                continue
            loan.activity_schedule(
                act_type_xmlid="equipment_loan.mail_activity_type_overdue",
                date_deadline=fields.Date.context_today(loan),
                user_id=(loan.user_id or self.env.ref("base.user_admin")).id,
                note=self.env._(
                    "%(item)s should have been returned by %(employee)s on %(date)s.",
                    item=loan.item_id.display_name,
                    employee=loan.employee_id.display_name,
                    date=loan.date_due,
                ),
            )
