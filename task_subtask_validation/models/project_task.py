from odoo import models, api, _
from odoo.exceptions import ValidationError

class ProjectTask(models.Model):
    _inherit = 'project.task'

    @api.constrains('stage_id')
    def _check_subtasks_before_close(self):
        """
        Prevent closing a task if any direct sub-tasks are still open.
        Triggers on stage change (drag & drop or form edit).
        """
        for task in self:
            # Skip if no stage or stage is not closed
            if not task.stage_id or not task.stage_id.fold:
                continue

            # Find open (not folded) sub-tasks
            open_subtasks = task.child_ids.filtered(lambda sub: not sub.stage_id.fold)

            if open_subtasks:
                # CHANGED: include batch_id with stage information
                pending_list = "\n- " + "\n- ".join(
                    f"{sub.name or sub.display_name} "
                    f"(Stage: {sub.stage_id.name or 'Unknown'}"
                    f" | Batch: {sub.batch_id.name if sub.batch_id else 'N/A'})"  # CHANGED
                    for sub in open_subtasks
                )

                raise ValidationError(
                    _(
                        f"Task '{task.name or task.display_name}' ko Done ya Closed nahi kar sakte!\n"
                        f"Pending sub-tasks hain:{pending_list}\n\n"
                        "Pehle in sub-tasks ko complete karen."
                    )
                )