"""Enregistrement des détentions depuis les fiches de la page Édition (spec 2026-12-07,
§7.3.2).

Les règles de `Ownership.clean()` (chevauchement, somme des parts ≤ 1) dépendent des
autres détentions de l'actif : elles sont vérifiées ici, ligne par ligne contre la base,
après les suppressions du même envoi — pas pendant `is_valid()`.
"""
from django.core.exceptions import ValidationError

from ..edition_cards import CardRejected


def save_ownerships(formset, user):
    """Suppressions, puis modifications, puis créations, chacune validée par
    `full_clean()`. À appeler dans une transaction : sur erreur, l'erreur est attachée à
    la ligne fautive et `CardRejected` est levée."""
    changed = formset.save(commit=False)
    deleted = [(instance, instance.pk) for instance in formset.deleted_objects]
    created = []
    forms = {id(form.instance): form for form in formset.forms}
    for instance, _pk in deleted:
        instance.delete()
    for instance in changed:
        if instance.pk is None:
            instance.created_by = user
            created.append(instance)
        try:
            instance.full_clean()
        except ValidationError as error:
            forms[id(instance)].add_error(None, error.messages)
            # Transaction annulée : les instances en mémoire retrouvent leur état.
            for removed, pk in deleted:
                removed.pk = pk
            for added in created:
                added.pk = None
            raise CardRejected from error
        instance.save()
