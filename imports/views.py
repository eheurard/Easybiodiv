import json
import logging
import os
import uuid

from django.conf import settings
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from .decorators import creator_required
from .forms import TemplateSheetsForm
from .services.constants import SHEET_CATEGORIES, SHEET_COLUMNS
from .services.excel_export import build_full_export
from .services.excel_parser import parse_file
from .services.excel_template import build_template
from .services.importer import save_import

logger = logging.getLogger(__name__)

_STATUS_MAP = {'ok': 'ok', 'duplicate': 'dup', 'error': 'error'}
_XLSX_CONTENT_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def _xlsx_response(buffer, filename):
    response = HttpResponse(buffer.getvalue(), content_type=_XLSX_CONTENT_TYPE)
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def _render_index(request, **context):
    """Page d'import, avec les catégories de feuilles de la modale du template."""
    context['sheet_categories'] = [
        {'key': key, 'label': label, 'sheets': sheets}
        for key, label, sheets in SHEET_CATEGORIES
    ]
    return render(request, 'imports/index.html', context)


@creator_required
def index(request):
    return _render_index(request)


@creator_required
@require_http_methods(['GET'])
def download_template(request):
    """Template vierge ; `?sheets=` (répétable) restreint les feuilles, toutes sinon."""
    form = TemplateSheetsForm(request.GET)
    if not form.is_valid():
        return HttpResponseBadRequest(_('Feuille inconnue.'))
    return _xlsx_response(
        build_template(form.cleaned_data['sheets']), 'easybiodiv_template.xlsx')


@creator_required
@require_http_methods(['GET'])
def export_all(request):
    """Toute la base au format du classeur d'import, réimportable tel quel.

    Chaque export est journalisé — qui, quand, combien de lignes : la base porte
    des données d'entreprises potentiellement sensibles (CLAUDE.md §10).
    """
    buffer, counts = build_full_export()
    logger.info(
        'Export complet par %s (id %s) : %s lignes, %s feuilles',
        request.user.username, request.user.pk, sum(counts.values()), len(counts),
    )
    return _xlsx_response(
        buffer, f'easybiodiv_export_{timezone.localdate():%Y-%m-%d}.xlsx')


@creator_required
@require_http_methods(['POST'])
def upload(request):
    if 'excel_file' not in request.FILES:
        return _render_index(request, error=_('Aucun fichier fourni.'))

    f = request.FILES['excel_file']
    if not f.name.lower().endswith('.xlsx'):
        return _render_index(request, error=_('Format invalide. Utilisez un fichier .xlsx.'))

    try:
        parsed = parse_file(f)
    except Exception:
        return _render_index(request, error=_('Fichier invalide ou corrompu. '
                                              'Vérifiez que le fichier est un .xlsx valide.'))

    tmp_dir = os.path.join(settings.MEDIA_ROOT, 'imports', 'tmp')
    os.makedirs(tmp_dir, exist_ok=True)
    import_key = str(uuid.uuid4())
    json_path = os.path.join(tmp_dir, f'{import_key}.json')
    with open(json_path, 'w', encoding='utf-8') as fp:
        json.dump({'sheets': parsed}, fp, ensure_ascii=False)

    request.session['import_key'] = import_key
    return redirect('imports:preview')


@creator_required
@require_http_methods(['GET'])
def preview(request):
    import_key = request.session.get('import_key')
    if not import_key:
        return redirect('imports:index')

    json_path = os.path.join(settings.MEDIA_ROOT, 'imports', 'tmp', f'{import_key}.json')
    if not os.path.exists(json_path):
        return redirect('imports:index')

    with open(json_path, encoding='utf-8') as fp:
        data = json.load(fp)

    sheets = []
    for sheet_name, rows in data['sheets'].items():
        columns = SHEET_COLUMNS.get(sheet_name, [])
        sheets.append({
            'name': sheet_name,
            'columns': columns,
            'rows': [{
                'status': _STATUS_MAP.get(r['status'], r['status']),
                'values': [r['data'].get(col, '') for col in columns],
                'error': r.get('message', ''),
            } for r in rows],
            'count_ok': sum(1 for r in rows if r['status'] == 'ok'),
            'count_dup': sum(1 for r in rows if r['status'] == 'duplicate'),
            'count_error': sum(1 for r in rows if r['status'] == 'error'),
        })

    has_importable = any(s['count_ok'] > 0 for s in sheets)
    return render(request, 'imports/preview.html', {
        'sheets': sheets,
        'has_importable': has_importable,
    })


@creator_required
@require_http_methods(['POST'])
def confirm(request):
    import_key = request.session.get('import_key')
    if not import_key:
        return redirect('imports:index')

    json_path = os.path.join(settings.MEDIA_ROOT, 'imports', 'tmp', f'{import_key}.json')
    if not os.path.exists(json_path):
        return redirect('imports:index')

    with open(json_path, encoding='utf-8') as fp:
        data = json.load(fp)

    counts = save_import(data['sheets'])

    os.unlink(json_path)
    del request.session['import_key']

    total = sum(counts.values())
    return _render_index(
        request,
        success=_('%(total)s enregistrement(s) importé(s) avec succès.') % {'total': total},
        counts=counts,
    )
