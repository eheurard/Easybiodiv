import io
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter, quote_sheetname
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from dashboard.models import (
    Asset, ClimateScenario, Commodity, Company, Country, Currency,
    ImpactCategory, Policy_Level, Policy_Subcategory, Policy_Type, Sector,
    SubnationalRegion, SubSector,
)
from .constants import (
    CHOICE_FIELDS, ENDPOINT_TYPE_MODEL_KEYS, ENDPOINT_TYPES, FK_FIELDS, SHEET_COLUMNS,
)
from .excel_parser import DB_IDENTIFIERS

_HEADER_FILL = PatternFill(start_color='1F7A4A', end_color='1F7A4A', fill_type='solid')
_HEADER_FONT = Font(bold=True, color='FFFFFF')
_HEADER_ALIGN = Alignment(horizontal='center')

# Feuille masquée des listes déroulantes : une colonne par référentiel, lue en
# base, exposée sous le nom défini `liste_<model_key>`.
_LISTS_SHEET = '_Listes'
# Lignes couvertes par les listes déroulantes, sous l'en-tête.
_VALIDATED_ROWS = 5000

# Colonnes qui désignent un référentiel sans figurer dans FK_FIELDS.
_EXTRA_LIST_COLUMNS = {
    'Flow': {'what': 'commodity'},
    'Company_Revenue': {'currency': 'currency'},
}
# Flow : la liste d'un nom d'extrémité suit le type choisi dans la colonne voisine.
_ENDPOINT_COLUMNS = {'from_name': 'from_type', 'to_name': 'to_type'}

# Énumérations qui ne sont pas déjà portées par CHOICE_FIELDS, ou dont la
# formulation aide au remplissage.
_EXTRA_ENUMS = {
    'Codes de dépendance': ['VL', 'L', 'M', 'H', 'VH'],
    'Classes de perte de biodiversité': ['Agriculture', 'Urbanisation', 'Mining'],
    'Niveaux de tier': ['0 (direct)', '1', '2', '3 (matière première)'],
    'Booléens': ['TRUE', 'FALSE'],
}


def write_header(ws, columns):
    """Ligne d'en-tete d'une feuille du classeur : noms de colonnes mis en
    forme et largeurs. Partagee avec l'export (imports/services/excel_export.py)
    pour que les deux classeurs se ressemblent."""
    for col_idx, col_name in enumerate(columns, 1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = _HEADER_ALIGN
        ws.column_dimensions[cell.column_letter].width = max(len(col_name) + 4, 15)


def build_template(sheets=None):
    """Classeur vierge : une feuille par table, plus `_Référence` et `_Listes`.

    `sheets` restreint les feuilles de données écrites (toutes si vide) ; elles
    gardent l'ordre de SHEET_COLUMNS. `_Référence` est toujours ajoutée, ainsi
    que `_Listes`, masquée, qui alimente les listes déroulantes des colonnes
    désignant un référentiel.
    """
    selected = set(sheets) if sheets else set(SHEET_COLUMNS)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    for sheet_name, columns in SHEET_COLUMNS.items():
        if sheet_name in selected:
            ws = wb.create_sheet(sheet_name)
            write_header(ws, columns)
            _add_list_validations(ws, sheet_name, columns)

    _build_reference_sheet(wb)
    _build_lists_sheet(wb)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer


def _list_name(model_key):
    return f'liste_{model_key}'


def _endpoint_list_name(endpoint_type):
    return f'liste_extremite_{endpoint_type}'


def _build_lists_sheet(wb):
    """Feuille masquée : valeurs de chaque référentiel en base et noms définis.

    `liste_extremite_<type>` (un par valeur de from_type / to_type, plus `vide`)
    alias la liste du référentiel correspondant ; `milieu` et `vide` pointent
    une cellule vide, ces extrémités n'ayant pas de nom.
    """
    ws = wb.create_sheet(_LISTS_SHEET)
    ws.sheet_state = 'hidden'
    sheet_ref = quote_sheetname(_LISTS_SHEET)
    refs = {}

    for col_idx, (model_key, (model, field)) in enumerate(DB_IDENTIFIERS.items(), 1):
        ws.cell(row=1, column=col_idx, value=model_key).font = _HEADER_FONT
        ws.cell(row=1, column=col_idx).fill = _HEADER_FILL
        values = (model.objects.exclude(**{field: ''}).order_by(field)
                  .values_list(field, flat=True).distinct())
        last_row = 1
        for last_row, value in enumerate(values, 2):
            ws.cell(row=last_row, column=col_idx, value=str(value))
        letter = get_column_letter(col_idx)
        ws.column_dimensions[letter].width = 30
        refs[model_key] = f'{sheet_ref}!${letter}$2:${letter}${max(last_row, 2)}'
        _define_name(wb, _list_name(model_key), refs[model_key])

    # Colonne laissée vide : cible des extrémités sans nom.
    empty_letter = get_column_letter(len(DB_IDENTIFIERS) + 1)
    empty_ref = f'{sheet_ref}!${empty_letter}$2'
    for endpoint_type in ENDPOINT_TYPES + ['vide']:
        model_key = ENDPOINT_TYPE_MODEL_KEYS.get(endpoint_type)
        _define_name(wb, _endpoint_list_name(endpoint_type),
                     refs[model_key] if model_key else empty_ref)


def _define_name(wb, name, ref):
    wb.defined_names[name] = DefinedName(name, attr_text=ref)


def _list_validation(formula):
    """Liste déroulante en mode avertissement : une valeur hors liste reste
    acceptée, puisqu'elle peut être déclarée dans une autre feuille du même
    fichier."""
    return DataValidation(
        type='list', formula1=formula, allow_blank=True,
        showErrorMessage=True, errorStyle='warning',
        errorTitle='Valeur inconnue',
        error=("Cette valeur n'existe pas en base. Continuez seulement si elle "
               "est déclarée dans une autre feuille de ce fichier."),
    )


def _add_list_validations(ws, sheet_name, columns):
    """Listes déroulantes sur les colonnes qui désignent un référentiel."""
    list_columns = {**FK_FIELDS.get(sheet_name, {}), **_EXTRA_LIST_COLUMNS.get(sheet_name, {})}
    for col_idx, column in enumerate(columns, 1):
        letter = get_column_letter(col_idx)
        if column in list_columns:
            dv = _list_validation(_list_name(list_columns[column]))
        elif sheet_name == 'Flow' and column in _ENDPOINT_COLUMNS:
            type_letter = get_column_letter(columns.index(_ENDPOINT_COLUMNS[column]) + 1)
            dv = _list_validation(
                f'INDIRECT("{_endpoint_list_name("")}"'
                f'&IF(${type_letter}2="","vide",${type_letter}2))')
        else:
            continue
        dv.add(f'{letter}2:{letter}{_VALIDATED_ROWS + 1}')
        ws.add_data_validation(dv)


def _write_column(ws, col_idx, title, sections):
    """Write a titled stack of (section_name, values) blocks in one column."""
    cell = ws.cell(row=1, column=col_idx, value=title)
    cell.font = _HEADER_FONT
    cell.fill = _HEADER_FILL

    row = 2
    bold = Font(bold=True)
    for section_name, values in sections:
        ws.cell(row=row, column=col_idx, value=section_name).font = bold
        row += 1
        for value in values:
            ws.cell(row=row, column=col_idx, value=value)
            row += 1
        row += 1


def _commodity_label(commodity):
    """« CO₂ — tCO₂e — co2 » : nom, unité et, s'il y en a une, clé technique."""
    parts = [commodity.name, commodity.unit]
    if commodity.key:
        parts.append(commodity.key)
    return ' — '.join(parts)


def _build_reference_sheet(wb):
    ws = wb.create_sheet('_Référence')

    db_sections = [
        ('Countries', Country.objects.values_list('name', flat=True)),
        ('SubnationalRegions', SubnationalRegion.objects.values_list('name', flat=True)),
        ('Commodities (nom — unité — clé)',
         [_commodity_label(c) for c in Commodity.objects.order_by('name')]),
        ('ImpactCategories (category_key)',
         ImpactCategory.objects.values_list('key', flat=True)),
        ('Policy_Types', Policy_Type.objects.values_list('name', flat=True)),
        ('Policy_Subcategories', Policy_Subcategory.objects.values_list('name', flat=True)),
        ('Policy_Levels', Policy_Level.objects.values_list('name', flat=True)),
        ('Currencies', Currency.objects.values_list('code', flat=True)),
        ('Sectors', Sector.objects.values_list('name', flat=True)),
        ('SubSectors', SubSector.objects.values_list('name', flat=True)),
        ('Companies', Company.objects.values_list('name', flat=True)),
        ('Assets', Asset.objects.values_list('name', flat=True)),
        ('ClimateScenarios (scenario_key)',
         ClimateScenario.objects.values_list('key', flat=True)),
    ]

    enum_sections = [
        ("Flow — kind", CHOICE_FIELDS['Flow']['kind']),
        ("Flow — scope (vide = undefined)", CHOICE_FIELDS['Flow']['scope']),
        ("Flow — from_type / to_type (vide = marché global)", ENDPOINT_TYPES),
        ("Asset — type", CHOICE_FIELDS['Asset']['type']),
        ("Asset — sensitive_zone_type", CHOICE_FIELDS['Asset']['sensitive_zone_type']),
        ("ClimateScenario — family", CHOICE_FIELDS['ClimateScenario']['family']),
        ("ScenarioVariable — key", CHOICE_FIELDS['ScenarioVariable']['key']),
    ] + list(_EXTRA_ENUMS.items())

    _write_column(ws, 1, 'Valeurs enregistrées en base', db_sections)
    _write_column(ws, 3, 'Valeurs autorisées', enum_sections)

    ws.column_dimensions['A'].width = 46
    ws.column_dimensions['C'].width = 46
