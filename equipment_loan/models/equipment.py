from odoo import api, fields, models
from odoo.exceptions import ValidationError


class EquipmentLoanItem(models.Model):
    _name = "equipment.loan.item"
    _description = "Loanable Equipment"
    _inherit = ["mail.thread"]
    _order = "name"

    name = fields.Char(required=True, tracking=True)
    code = fields.Char(string="Internal Reference", copy=False)
    category = fields.Selection(
        [
            ("laptop", "Laptop"),
            ("phone", "Phone"),
            ("tool", "Tool"),
            ("other", "Other"),
        ],
        default="other",
        required=True,
    )
    serial_number = fields.Char()
    state = fields.Selection(
        [
            ("available", "In Service"),
            ("maintenance", "In Maintenance"),
            ("retired", "Retired"),
        ],
        string="Status",
        default="available",
        required=True,
        copy=False,
        tracking=True,
    )
    notes = fields.Text()
    active = fields.Boolean(default=True)
    loan_ids = fields.One2many("equipment.loan", "item_id", string="Loans")
    loan_count = fields.Integer(compute="_compute_loan_count")
    current_loan_id = fields.Many2one(
        "equipment.loan", compute="_compute_current_loan", store=True
    )
    current_employee_id = fields.Many2one(
        "hr.employee",
        string="Currently With",
        related="current_loan_id.employee_id",
        store=True,
    )
    is_lent = fields.Boolean(
        string="Lent", compute="_compute_current_loan", store=True
    )

    @api.depends("loan_ids.state")
    def _compute_current_loan(self):
        for item in self:
            loan = item.loan_ids.filtered(lambda l: l.state == "lent")[:1]
            item.current_loan_id = loan
            item.is_lent = bool(loan)

    def _compute_loan_count(self):
        for item in self:
            item.loan_count = len(item.loan_ids)

    @api.constrains("code")
    def _check_code_unique(self):
        for item in self.filtered("code"):
            if self.with_context(active_test=False).search_count(
                [("code", "=", item.code), ("id", "!=", item.id)]
            ):
                raise ValidationError(
                    self.env._("The internal reference %s is already in use.", item.code)
                )

    @api.constrains("state")
    def _check_state_not_lent(self):
        for item in self.filtered(lambda i: i.state != "available" and i.is_lent):
            raise ValidationError(
                self.env._(
                    "%s is currently lent. Mark it as returned before changing its status.",
                    item.display_name,
                )
            )

    def action_set_maintenance(self):
        self.write({"state": "maintenance"})

    def action_set_available(self):
        self.write({"state": "available"})

    def action_retire(self):
        self.write({"state": "retired"})

    def action_view_loans(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "equipment_loan.action_equipment_loan"
        )
        action["domain"] = [("item_id", "=", self.id)]
        action["context"] = {"default_item_id": self.id}
        return action
