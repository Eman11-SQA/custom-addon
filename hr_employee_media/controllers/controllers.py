# -*- coding: utf-8 -*-
from odoo import http


class HrEmployeeMedia(http.Controller):
    @http.route('/hr_employee_media/hr_employee_media', auth='public')
    def index(self, **kw):
        return "Hello, world"

    @http.route('/hr_employee_media/hr_employee_media/objects', auth='public')
    def list(self, **kw):
        return http.request.render('hr_employee_media.listing', {
            'root': '/hr_employee_media/hr_employee_media',
            'objects': http.request.env['hr_employee_media.hr_employee_media'].search([]),
        })

    @http.route('/hr_employee_media/hr_employee_media/objects/<model("hr_employee_media.hr_employee_media"):obj>', auth='public')
    def object(self, obj, **kw):
        return http.request.render('hr_employee_media.object', {
            'object': obj
        })

