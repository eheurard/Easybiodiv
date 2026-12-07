"""Enregistrement des détentions depuis les fiches de la page Édition (spec 2026-12-07,
§7.3.2).

Les règles de `Ownership.clean()` (chevauchement, somme des parts ≤ 1) dépendent des
autres détentions de l'actif : elles sont vérifiées ici contre l'état final de la base,
une fois tout l'envoi appliqué — pas pendant `is_valid()`, ni ligne par ligne pendant
l'écriture (un transfert de parts entre deux détenteurs serait refusé à tort).
"""
from django.core.exceptions import ValidationError

from ..edition_cards import CardRejected


def _reject(form, error, deleted, created):
    """Attache l'erreur à la ligne et lève `CardRejected` (transaction annulée) ; les
    instances en mémoire retrouvent leur état pour le réaffichage."""
    form.add_error(None, error.messages)
    for removed, pk in deleted:
        removed.pk = pk
    for added in created:
        added.pk = None
    raise CardRejected from error


def save_ownerships(formset, user):
    """Suppressions, puis écriture des lignes modifiées et nouvelles (champs et
    contraintes vérifiés), puis `Ownership.clean()` sur chacune contre l'état final.
    À appeler dans une transaction."""
    changed = formset.save(commit=False)
    deleted = [(instance, instance.pk) for instance in formset.deleted_objects]
    created = [instance for instance in changed if instance.pk is None]
    forms = {id(form.instance): form for form in formset.forms}
    for instance, _pk in deleted:
        instance.delete()
    for instance in changed:
        if instance.pk is None:
            instance.created_by = user
        try:
            instance.clean_fields()
            instance.validate_constraints()
        except ValidationError as error:
            _reject(forms[id(instance)], error, deleted, created)
        instance.save()
    for instance in changed:
        try:
            instance.clean()
        except ValidationError as error:
            _reject(forms[id(instance)], error, deleted, created)
