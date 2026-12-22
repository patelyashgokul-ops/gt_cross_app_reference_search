from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import SearchCommon


@tagged("post_install", "-at_install")
class TestWorkspace(SearchCommon):
    def test_options(self):
        for user in (self.admin, self.portal):
            with self.assertRaises(AccessError):
                self.as_user(user).workspace_options()
        self.assertEqual([c["id"] for c in self.service.workspace_options()], [self.a.id])
        self.a.gt_search_sales = False
        self.b.gt_search_enabled = False
        options = self.as_user(self.broad, self.both).workspace_options()
        self.assertEqual(options, [dict(id=self.a.id, name=self.a.name,
                                       categories=["purchase", "accounting", "inventory", "lots"])])
        self.a.gt_search_enabled = False
        self.assertEqual(self.service.workspace_options(), [])
