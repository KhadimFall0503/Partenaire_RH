from django.db.models import Q

from .models import Clientele, Diagnostic, Service, TypeForfait

Besoin = Diagnostic.Besoin
Intervention = Diagnostic.Intervention

REGLES_SERVICES = {
    Besoin.RECRUTEMENT: Q(categorie__nom__icontains="recrutement"),
    Besoin.ADMINISTRATION: Q(categorie__nom__icontains="gestion du personnel"),
    Besoin.STRUCTURATION: Q(categorie__nom__icontains="structuration") & ~Q(nom__icontains="opérations"),
    Besoin.OPERATIONS: Q(nom__icontains="opérations") | Q(nom__icontains="bailleurs"),
    Besoin.GOUVERNANCE: Q(categorie__nom__icontains="OBNL"),
    Besoin.MENSUEL: Q(categorie__nom__icontains="mensuel") | Q(nom__icontains="récurrent"),
    Besoin.INCONNU: Q(nom__icontains="bilan") | Q(nom__icontains="récurrent"),
}

REGLES_FORFAIT = {
    Intervention.PONCTUEL: "ponctuel",
    Intervention.PROJET: "projet",
    Intervention.REGULIER: "mensuel",
}


def recommander(diagnostic):
    clienteles = [diagnostic.type_organisation, Clientele.COMMUNE]
    base = Service.objects.filter(
        actif=True, categorie__actif=True, clientele__in=clienteles
    ).order_by("categorie__ordre", "ordre")

    services = list(base.filter(REGLES_SERVICES[diagnostic.besoin])[:3])
    if not services:
        services = list(base[:3])

    mot_cle = REGLES_FORFAIT.get(diagnostic.intervention)
    if mot_cle is None:
        mot_cle = "mensuel" if diagnostic.besoin == Besoin.MENSUEL else "projet"
    type_forfait = TypeForfait.objects.filter(nom__icontains=mot_cle).first()

    return services, type_forfait