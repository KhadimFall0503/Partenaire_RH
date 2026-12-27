from datetime import timedelta

from django import template
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from pages.models import DemandeContact, DemandeSoumission, Diagnostic, RendezVous, Ressource, Service

register = template.Library()

MENU = [
    ("Principal", [
        ("Tableau de bord", "admin:index", None),
        ("Demandes", "admin:pages_demandecontact_changelist", "pages.view_demandecontact"),
        ("Soumissions", "admin:pages_demandesoumission_changelist", "pages.view_demandesoumission"),
        ("Rendez-vous", "admin:pages_rendezvous_changelist", "pages.view_rendezvous"),
        ("Diagnostics", "admin:pages_diagnostic_changelist", "pages.view_diagnostic"),
        ("Services", "admin:pages_service_changelist", "pages.view_service"),
        ("Forfaits", "admin:pages_forfait_changelist", "pages.view_forfait"),
        ("Problématiques", "admin:pages_problematique_changelist", "pages.view_problematique"),
        ("Ressources", "admin:pages_ressource_changelist", "pages.view_ressource"),
        ("Infolettre", "admin:pages_abonneinfolettre_changelist", "pages.view_abonneinfolettre"),
        ("Pages", "admin:pages_page_changelist", "pages.view_page"),
        ("Statistiques", "admin_statistiques", None),
        ("Utilisateurs", "admin:auth_user_changelist", "auth.view_user"),
        ("Paramètres", "admin:pages_parametres_changelist", "pages.view_parametres"),
    ]),
    ("Configuration", [
        ("Disponibilités", "admin:pages_disponibilite_changelist", "pages.view_disponibilite"),
        ("Jours fermés", "admin:pages_jourferme_changelist", "pages.view_jourferme"),
        ("Catégories de services", "admin:pages_categorieservice_changelist", "pages.view_categorieservice"),
        ("Types de forfaits", "admin:pages_typeforfait_changelist", "pages.view_typeforfait"),
        ("Catégories de ressources", "admin:pages_categorieressource_changelist", "pages.view_categorieressource"),
        ("Groupes", "admin:auth_group_changelist", "auth.view_group"),
        ("Tentatives de connexion", "admin:axes_accessattempt_changelist", "axes.view_accessattempt"),
    ]),
]


@register.simple_tag(takes_context=True)
def menu_admin(context):
    request = context["request"]
    user = request.user
    index = reverse("admin:index")
    groupes = []
    for titre, liens in MENU:
        items = []
        for libelle, nom, perm in liens:
            if perm and not user.has_perm(perm):
                continue
            try:
                url = reverse(nom)
            except NoReverseMatch:
                continue
            actif = request.path == url if url == index else request.path.startswith(url)
            items.append({"libelle": libelle, "url": url, "actif": actif})
        if items:
            groupes.append({"titre": titre, "items": items})
    return groupes


@register.simple_tag
def tableau_de_bord():
    maintenant = timezone.now()
    il_y_a_30j = maintenant - timedelta(days=30)
    aujourd_hui = timezone.localdate()
    debut_mois = aujourd_hui.replace(day=1)
    lundi = aujourd_hui - timedelta(days=aujourd_hui.weekday())

    a_traiter = DemandeContact.objects.filter(statut=DemandeContact.Statut.NOUVELLE).count()
    ressources = Ressource.objects.filter(publie=True)
    rdv_confirmes = RendezVous.objects.filter(statut=RendezVous.Statut.CONFIRME)
    rdv_semaine = rdv_confirmes.filter(
        debut__date__gte=lundi, debut__date__lt=lundi + timedelta(days=7)
    ).count()

    stats = [
        {"titre": "Demandes de contact",
         "valeur": DemandeContact.objects.filter(cree_le__gte=il_y_a_30j).count(),
         "detail": f"{a_traiter} à traiter"},
        {"titre": "Consultations réservées",
         "valeur": RendezVous.objects.filter(cree_le__gte=il_y_a_30j).exclude(statut=RendezVous.Statut.ANNULE).count(),
         "detail": f"{rdv_semaine} cette semaine"},
                {"titre": "Demandes de soumission",
         "valeur": DemandeSoumission.objects.filter(cree_le__gte=il_y_a_30j).count(),
         "detail": f"{DemandeSoumission.objects.filter(statut=DemandeSoumission.Statut.NOUVELLE).count()} à traiter"},
    ]

    semaines = []
    for i in range(7, -1, -1):
        debut = lundi - timedelta(weeks=i)
        fin = debut + timedelta(days=7)
        nb = DemandeContact.objects.filter(cree_le__date__gte=debut, cree_le__date__lt=fin).count()
        nb += RendezVous.objects.filter(cree_le__date__gte=debut, cree_le__date__lt=fin).count()
        semaines.append({"label": f"S{debut.isocalendar().week}", "nb": nb, "actuelle": i == 0})
    maximum = max((s["nb"] for s in semaines), default=0) or 1
    for s in semaines:
        s["hauteur"] = max(6, round(s["nb"] / maximum * 100))

    return {
        "stats": stats,
        "dernieres": DemandeContact.objects.all()[:5],
        "prochains": rdv_confirmes.filter(debut__gte=maintenant).order_by("debut")[:3],
        "semaines": semaines,
    }