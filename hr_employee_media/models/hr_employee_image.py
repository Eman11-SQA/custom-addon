# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
import uuid
import base64
import tempfile
import os
from odoo.exceptions import UserError
# from ...fsz_advance_attendance.utils.WCService import WCService
class HrEmployeeImage(models.Model):
    _name = "hr.employee.image"
    _description = "Employee Additional Images"
    _order = "sequence, id"

    def _default_uuid(self):
        return str(uuid.uuid4())

    image_uuid = fields.Char(
        string="UUID",
        default=_default_uuid,
        readonly=True,
        required=False,
        copy=False,
        index=True,
        help="Unique identifier for this image"
    )

    name = fields.Char("Title", required=True)
    description = fields.Text("Description")
    image = fields.Binary(string="Image", attachment=True, required=True)
    sequence = fields.Integer(string="Sequence", default=10)
    employee_id = fields.Many2one(
        'hr.employee', string="Employee",
        required=True, ondelete='cascade',
        index=True
    )
    image_type = fields.Selection([
        ('profile', 'Profile Photo'),
        ('id_photo', 'ID Photo'),
        ('certificate', 'Certificate'),
        ('event', 'Event Photo'),
        ('other', 'Other')
    ], string="Type", default='other', required=False)
    image_date = fields.Date("Date", default=fields.Date.today, help="Date when the image was taken")

    # New fields for S3 and Rekognition integration
    face_id = fields.Char(string="Face ID", help="AWS Rekognition Face ID for facial recognition")
    s3_image_url = fields.Char(string="S3 Image URL", readonly=True,
                               help="URL of image in S3 bucket")
    attachment = fields.Char(string="Attachment", readonly=True,
                               help="URL of image")

    _sql_constraints = [
        ('image_uuid_unique', 'UNIQUE(image_uuid)', 'The UUID must be unique!')
    ]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('image'):
                self._process_image_upload(vals)

        return super(HrEmployeeImage, self).create(vals_list)

    def write(self, vals):
        if vals.get('image'):
            self._process_image_upload(vals)

        return super(HrEmployeeImage, self).write(vals)

    # def _process_image_upload(self, vals):
    #     """Process image upload to S3 and face recognition."""
    #     wcs = WCService()

        # Create a temporary file to store the image
        with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as temp_image:
            temp_image.write(base64.b64decode(vals['image']))
            temp_image_path = temp_image.name

        try:
            # Use the UUID as the unique identifier
            image_id = vals.get('image_uuid') or self.image_uuid or self._default_uuid()

            if 'employee_id' in vals and vals['employee_id']:
                employee = self.env['hr.employee'].browse(vals['employee_id'])
                upload_id = f"{employee.id_uuid or employee.id}_{image_id}"
            elif self.employee_id:
                upload_id = f"{self.employee_id.id_uuid or self.employee_id.id}_{image_id}"
            else:
                upload_id = image_id

            # Upload to S3
            result = wcs.upload_employee_profile(
                employee_id=upload_id,
                image_path=temp_image_path
            )

            # Handle the verification failure specifically
            if not result.get('success'):
                # If we have an error message about face verification
                if result.get('error') and 'Face verification failed' in result.get('error'):
                    # Post a message to the chatter
                    if hasattr(self, 'message_post') and self.id:
                        self.message_post(
                            body=result.get('error'),
                            subject="Face Verification Failed"
                        )
                    # Raise a user-friendly warning that will stop the save process
                    raise UserError(_(
                        "Face verification failed: This image appears to be a different person than the employee's existing profile. "
                        "Please verify the image and try again."
                    ))
                # Handle other types of errors with a message but continue
                elif hasattr(self, 'message_post') and self.id:
                    self.message_post(
                        body=f"Failed to upload image to recognition service: {result.get('error')}",
                        subject="Image Upload Error"
                    )
                return

            if result.get('success'):
                vals['face_id'] = result.get('face_id')
                vals['s3_image_url'] = result.get('s3_path')

        finally:
            # Clean up the temporary file
            if os.path.exists(temp_image_path):
                os.unlink(temp_image_path)
