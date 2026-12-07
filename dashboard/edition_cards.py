"""Cartes éditables des fiches de la page Édition (spec 2026-12-07, §7).

Une carte = un formulaire (`kind='fields'`) ou un formset (`kind='table'`) sur l'objet
de la fiche. Chaque entité déclare ses cartes dans un dictionnaire `{clé: EditCard}` ;
une seule vue POST par entité les enregistre via `card_post`.
"""
import datetime
from collections import namedtuple
from decimal import Decimal

from django.db import transaction
from django.forms import BaseFormSet, ModelChoiceField
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.formats import date_format, number_format
from django.utils.translation import gettext as _

from .forms_commodities import format_factor

EMPTY = '—'

# `build(obj, data)` construit le formulaire ou le formset (non lié si `data` est None).
# `save(bound, obj, user)` l'enregistre ; None → `save_bound`. `template` remplace le
# gabarit générique de la carte.
EditCard = namedtuple('EditCard', ['key', 'title', 'kind', 'build', 'save', 'template'],
                      defaults=[None, None])


class CardRejected(Exception):
    """Levée par un `save` après avoir attaché ses erreurs au formulaire : la
    transaction est annulée et la carte réaffichée en édition."""


def can_edit(user):
    return user.is_authenticated and user.role == 'CREATOR'


def save_formset(formset, user):
    """Suppressions d'abord (contraintes d'unicité), puis ajouts et modifications ;
    `created_by` renseigné sur les nouvelles lignes des modèles qui le portent."""
    changed = formset.save(commit=False)
    for instance in formset.deleted_objects:
        instance.delete()
    has_author = any(f.name == 'created_by' for f in formset.model._meta.fields)
    for instance in changed:
        if has_author and instance.pk is None:
            instance.created_by = user
        instance.save()
    formset.save_m2m()


def save_bound(bound, obj, user):
    if isinstance(bound, BaseFormSet):
        save_formset(bound, user)
    else:
        bound.save()


def _choice_label(field, value):
    for key, label in field.choices:
        if isinstance(label, (list, tuple)):  # groupe d'options
            for sub_key, sub_label in label:
                if str(sub_key) == str(value):
                    return str(sub_label)
        elif str(key) == str(value):
            return str(label)
    return str(value)


def display_value(form, name):
    """Valeur de l'instance pour le champ `name`, formatée pour la lecture. Un
    formulaire peut fournir `display_<name>()` pour un affichage propre."""
    custom = getattr(form, f'display_{name}', None)
    if custom is not None:
        return custom() or EMPTY
    field = form.fields[name]
    value = getattr(form.instance, name, None)
    if value is None or value == '':
        return EMPTY
    if isinstance(value, bool):
        return _('Oui') if value else _('Non')
    if isinstance(field, ModelChoiceField):
        return str(value)
    if getattr(field, 'choices', None) is not None:
        return _choice_label(field, value)
    if isinstance(value, float):
        return format_factor(value)
    if isinstance(value, Decimal):
        return number_format(value, use_l10n=True, force_grouping=True)
    if isinstance(value, datetime.date):
        return date_format(value, 'SHORT_DATE_FORMAT')
    return str(value)


def _visible_names(form):
    return [f.name for f in form.visible_fields() if f.name != 'DELETE']


def display_rows(form):
    return [{'label': form.fields[name].label, 'value': display_value(form, name)}
            for name in _visible_names(form)]


def display_table(formset):
    names = _visible_names(formset.empty_form)
    return {
        'headers': [formset.empty_form.fields[name].label for name in names],
        'rows': [[display_value(form, name) for name in names]
                 for form in formset.initial_forms],
    }


def card_contexts(request, obj, cards, url_name, failed=None):
    """Contexte de chaque carte, `{clé: {...}}` ; `failed` : `{clé: formulaire lié}`."""
    failed = failed or {}
    editable = can_edit(request.user)
    contexts = {}
    for key, card in cards.items():
        # La lecture part toujours de la base : un formulaire refusé a modifié son
        # instance en mémoire (valeurs rejetées), il ne sert qu'à la partie édition.
        read_form = card.build(obj, None)
        form = failed.get(key) or read_form
        if not isinstance(form, BaseFormSet):
            form.auto_id = f'id_{key}-%s'  # identifiants uniques sur la fiche
        if card.kind == 'table':
            read = display_table(read_form)
        elif card.kind == 'fields':
            read = display_rows(read_form)
        else:
            read = None
        contexts[key.replace('-', '_')] = {
            'key': key, 'title': card.title, 'kind': card.kind, 'form': form,
            'read_form': read_form,
            'template': card.template, 'editing': key in failed, 'read': read,
            'action': reverse(url_name, args=[obj.pk, key]), 'can_edit': editable,
        }
    return contexts


def card_post(request, obj, cards, key, render, detail_url):
    """Enregistre la carte `key` ; en erreur, réaffiche la fiche avec la carte ouverte."""
    card = cards.get(key)
    if card is None:
        raise Http404
    bound = card.build(obj, request.POST)
    if bound.is_valid():
        try:
            with transaction.atomic():
                (card.save or save_bound)(bound, obj, request.user)
            return redirect(f'{detail_url}#card-{key}')
        except CardRejected:
            pass
    # Les instances du formulaire invalide ont été modifiées en mémoire : on relit la base.
    return render(request, type(obj).objects.get(pk=obj.pk), failed={key: bound})
