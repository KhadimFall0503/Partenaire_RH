from datetime import timedelta

from django.contrib import admin
from django.db.models import Count
from django.db.models.functions import TruncMonth
from django.template.response import TemplateResponse
from django.utils import timezone

from .models import Clientele, DemandeContact, DemandeSoumission, Diagnostic, RendezVous

MOIS_COURTS = ["janv.", "févr.", "mars", "avr.", "mai", "juin",
               "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def _premiers_des_mois(nombre):
    mois = []
    courant = timezone.localdate().replace(day=1)
    for _ in range(nombre):
        mois.insert(0, courant)
        courant = (courant - timedelta(days=1)).replace(day=1)
    return mois


def _compter_par_mois(queryset, champ, debut):
    lignes = (
        queryset.filter(**{f"{champ}__date__gte": debut})
        .annotate(mois=TruncMonth(champ))
        .values("mois")
        .annotate(nb=Count("id"))
    )
    return {timezone.localtime(l["mois"]).date().replace(day=1): l["nb"] for l in lignes}


def _repartition(queryset, champ, libelles):
    total = queryset.count() or 1
    lignes = queryset.values(champ).annotate(nb=Count("id")).order_by("-nb")
    return [
        {"libelle": libelles.get(l[champ], l[champ] or "Non précisé"), "nb": l["nb"],
         "pourcentage": round(l["nb"] / total * 100)}
        for l in lignes
    ]


def statistiques(request):
    mois = _premiers_des_mois(6)
    debut = mois[0]

    sources = {
        "contact": _compter_par_mois(DemandeContact.objects, "cree_le", debut),
        "soumission": _compter_par_mois(DemandeSoumission.objects, "cree_le", debut),
        "rendezvous": _compter_par_mois(RendezVous.objects, "cree_le", debut),
        "diagnostic": _compter_par_mois(Diagnostic.objects, "cree_le", debut),
    }
    activite = []
    for m in mois:
        ligne = {cle: valeurs.get(m, 0) for cle, valeurs in sources.items()}
        ligne["total"] = sum(ligne.values())
        ligne["libelle"] = f"{MOIS_COURTS[m.month - 1]} {m.year}"
        activite.append(ligne)
    maximum = max((l["total"] for l in activite), default=0) or 1
    for ligne in activite:
        ligne["hauteur"] = max(4, round(ligne["total"] / maximum * 100))

    soumissions = DemandeSoumission.objects
    acceptees = soumissions.filter(statut=DemandeSoumission.Statut.ACCEPTEE).count()
    refusees = soumissions.filter(statut=DemandeSoumission.Statut.REFUSEE).count()
    decidees = acceptees + refusees

    indicateurs = [
        {"titre": "Demandes de contact", "valeur": DemandeContact.objects.count(), "detail": "depuis le début"},
        {"titre": "Soumissions", "valeur": soumissions.count(), "detail": f"{acceptees} acceptées"},
        {"titre": "Taux d'acceptation",
         "valeur": f"{round(acceptees / decidees * 100)} %" if decidees else "—",
         "detail": "soumissions décidées"},
        {"titre": "Consultations", "valeur": RendezVous.objects.exclude(statut=RendezVous.Statut.ANNULE).count(),
         "detail": f"{RendezVous.objects.filter(statut=RendezVous.Statut.ANNULE).count()} annulées"},
    ]

    services = (
        soumissions.exclude(service=None)
        .values("service__nom").annotate(nb=Count("id")).order_by("-nb")[:5]
    )
    total_services = sum(s["nb"] for s in services) or 1

    clienteles = {Clientele.PME: 0, Clientele.OBNL: 0}
    for qs, champ in ((DemandeContact.objects, "type_organisation"),
                      (DemandeSoumission.objects, "type_organisation"),
                      (RendezVous.objects, "type_organisation"),
                      (Diagnostic.objects, "type_organisation")):
        for ligne in qs.values(champ).annotate(nb=Count("id")):
            if ligne[champ] in clienteles:
                clienteles[ligne[champ]] += ligne["nb"]
    total_clienteles = sum(clienteles.values()) or 1

    context = {
        **admin.site.each_context(request),
        "title": "Statistiques",
        "indicateurs": indicateurs,
        "activite": activite,
        "besoins": _repartition(Diagnostic.objects, "besoin", dict(Diagnostic.Besoin.choices)),
        "statuts": _repartition(soumissions, "statut", dict(DemandeSoumission.Statut.choices)),
        "services": [
            {"libelle": s["service__nom"], "nb": s["nb"], "pourcentage": round(s["nb"] / total_services * 100)}
            for s in services
        ],
        "clienteles": [
            {"libelle": "PME", "nb": clienteles[Clientele.PME],
             "pourcentage": round(clienteles[Clientele.PME] / total_clienteles * 100)},
            {"libelle": "OBNL", "nb": clienteles[Clientele.OBNL],
             "pourcentage": round(clienteles[Clientele.OBNL] / total_clienteles * 100)},
        ],
    }
    return TemplateResponse(request, "admin/statistiques.html", context)