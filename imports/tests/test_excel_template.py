import io
import openpyxl
from django.test import TestCase
from openpyxl.utils import get_column_letter

from dashboard.models import Commodity
from imports.services.constants import SHEET_COLUMNS
from imports.services.excel_template import build_template


class BuildTemplateTest(TestCase):
    def setUp(self):
        self.buffer = build_template()
        self.wb = openpyxl.load_workbook(self.buffer)

    def test_all_data_sheets_present(self):
        for sheet_name in SHEET_COLUMNS:
            self.assertIn(sheet_name, self.wb.sheetnames, f'Missing sheet: {sheet_name}')

    def test_reference_sheet_present(self):
        self.assertIn('_Référence', self.wb.sheetnames)

    def test_sheet_headers_match_constants(self):
        for sheet_name, expected_cols in SHEET_COLUMNS.items():
            ws = self.wb[sheet_name]
            actual_headers = [ws.cell(1, i + 1).value for i in range(len(expected_cols))]
            self.assertEqual(actual_headers, expected_cols, f'Wrong headers in {sheet_name}')

    def test_returns_bytes_buffer(self):
        buf = build_template()
        self.assertIsInstance(buf, io.BytesIO)
        self.assertGreater(len(buf.getvalue()), 0)


class BuildTemplateSelectionTest(TestCase):
    def test_only_selected_sheets_in_declared_order(self):
        wb = openpyxl.load_workbook(build_template(['Flow', 'Country']))
        self.assertEqual(wb.sheetnames, ['Country', 'Flow', '_Référence', '_Listes'])

    def test_empty_selection_means_all_sheets(self):
        wb = openpyxl.load_workbook(build_template([]))
        self.assertEqual(wb.sheetnames, [*SHEET_COLUMNS, '_Référence', '_Listes'])


class TemplateListValidationTest(TestCase):
    def setUp(self):
        Commodity.objects.create(name='Soja')
        Commodity.objects.create(name='Cacao')
        self.wb = openpyxl.load_workbook(build_template())

    def _validation(self, sheet_name, column):
        ws = self.wb[sheet_name]
        letter = get_column_letter(SHEET_COLUMNS[sheet_name].index(column) + 1)
        for dv in ws.data_validations.dataValidation:
            if f'{letter}2' in dv.sqref:
                return dv
        return None

    def test_lists_sheet_hidden_with_db_values(self):
        ws = self.wb['_Listes']
        self.assertEqual(ws.sheet_state, 'hidden')
        header = [c.value for c in ws[1]]
        col = header.index('commodity') + 1
        expected = list(Commodity.objects.order_by('name').values_list('name', flat=True))
        last = len(expected) + 1
        self.assertIn('Soja', expected)
        self.assertEqual([ws.cell(r, col).value for r in range(2, last + 2)], expected + [None])
        self.assertEqual(
            self.wb.defined_names['liste_commodity'].attr_text,
            f"'_Listes'!${get_column_letter(col)}$2:${get_column_letter(col)}${last}")

    def test_flow_what_lists_commodities(self):
        dv = self._validation('Flow', 'what')
        self.assertEqual((dv.type, dv.formula1), ('list', 'liste_commodity'))
        self.assertEqual(dv.errorStyle, 'warning')

    def test_fk_columns_get_their_list(self):
        self.assertEqual(self._validation('Ownership', 'asset_name').formula1, 'liste_asset')
        self.assertEqual(
            self._validation('CharacterizationFactor', 'category_key').formula1,
            'liste_impact_category')

    def test_flow_endpoint_name_follows_its_type(self):
        type_letter = get_column_letter(SHEET_COLUMNS['Flow'].index('from_type') + 1)
        formula = self._validation('Flow', 'from_name').formula1
        self.assertIn('INDIRECT("liste_extremite_"', formula)
        self.assertIn(f'${type_letter}2', formula)
        names = self.wb.defined_names
        self.assertEqual(names['liste_extremite_asset'].attr_text,
                         names['liste_asset'].attr_text)
        self.assertEqual(names['liste_extremite_milieu'].attr_text,
                         names['liste_extremite_vide'].attr_text)

    def test_plain_columns_have_no_list(self):
        self.assertIsNone(self._validation('Flow', 'quantity'))
