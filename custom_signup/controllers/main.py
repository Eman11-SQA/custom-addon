from odoo import http
from odoo.http import request
from odoo.addons.auth_signup.controllers.main import AuthSignupHome
import base64

class CustomSignupController(AuthSignupHome):

    @http.route('/custom/signup', type='http', auth='public', website=True, csrf=True)
    def signup_choice(self, **kw):
        """Signup choice page (Vendor or Retailer)"""
        return request.render('custom_signup.signup_choice_page')

    @http.route('/custom/signup/form', type='http', auth='public', website=True, csrf=True)
    def signup_form(self, **kw):
        user_type = kw.get('type')
        if not user_type:
            return request.redirect('/custom/signup')

        employees = request.env['hr.employee'].sudo().search([])

        if request.httprequest.method == 'POST':
            signup_vals = {
                'name': kw.get('name'),
                'login': kw.get('login'),
                'password': kw.get('password'),
            }

            try:
                # Create res.users
                user = request.env['res.users'].sudo().signup(signup_vals)

                # Handle file uploads
                document_file = kw.get('document_file')
                cnic_front = kw.get('cnic_front')
                cnic_back = kw.get('cnic_back')

                # Convert files to binary if uploaded
                document_bin = base64.b64encode(document_file.read()) if document_file else False
                cnic_front_bin = base64.b64encode(cnic_front.read()) if cnic_front else False
                cnic_back_bin = base64.b64encode(cnic_back.read()) if cnic_back else False

                # Save in custom.signup model
                request.env['custom.signup'].sudo().create({
                    'name': kw.get('name'),
                    'email': kw.get('login'),
                    'phone': kw.get('phone'),
                    'user_type': user_type,
                    'company_name': kw.get('company_name') if user_type == 'vendor' else False,
                    'employee_id': int(kw.get('employee_id')) if kw.get('employee_id') else False,
                    # 'document_file': document_bin,
                    # 'document_file_name': getattr(document_file, 'filename', '') if document_file else '',
                    'cnic_front': cnic_front_bin,
                    'cnic_front_name': getattr(cnic_front, 'filename', '') if cnic_front else '',
                    'cnic_back': cnic_back_bin,
                    'cnic_back_name': getattr(cnic_back, 'filename', '') if cnic_back else '',
                })

                return request.render(
                    'custom_signup.signup_success',
                    {'name': kw.get('name')}
                )

            except Exception as e:
                return request.render(
                    'custom_signup.signup_form_page',
                    {'error': str(e), 'user_type': user_type, 'employees': employees}
                )

        # GET request
        return request.render(
            'custom_signup.signup_form_page',
            {'csrf_token': request.csrf_token(), 'user_type': user_type, 'employees': employees}
        )
