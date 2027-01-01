from datetime import timedelta

from django import template
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from pages.models import DemandeContact, DemandeSoumission, RendezVous, Service

register = template.Library()

# Menu de gauche : (libellé, nom d'URL, permission requise)
# Un lien n'apparaît que si l'utilisateur a la permission et si l'URL existe.
MENU = [
    ("Principal", [
        ("Tableau de bord", "admin:index", None),
        ("Demandes", "admin:pages_demandecontact_changelist", "pages.view_demandecontact"),
        ("Soumissions", "admin:pages_demandesoumission_changelist", "pages.view_demandesoumission"),
        ("Rendez-vous", "admin:pages_rendezvous_changelist", "pages.view_rendezvous"),
        ("Services", "admin:pages_service_changelist", "pages.view_service"),
        ("Forfaits", "admin:pages_forfait_changelist", "pages.view_forfait"),
        ("Problématiques", "admin:pages_problematique_changelist", "pages.view_problematique"),
        ("Ressources", "admin:pages_ressource_changelist", "pages.view_ressource"),
        ("Achats", "admin:pages_achat_changelist", "pages.view_achat"),
        ("Infolettre", "admin:pages_abonneinfolettre_changelist", "pages.view_abonneinfolettre"),
        ("Pages", "admin:pages_page_changelist", "pages.view_page"),
        ("Statistiques", "admin_statistiques", None),
        ("Utilisateurs", "admin:auth_user_changelist", "auth.view_user"),
        ("Paramètres", "admin:pages_parametres_changelist", "pages.view_parametres"),
    ]),
    ("Configuration", [
        ("Disponibilités", "admin:pages_disponibilite_changelist", "pages.view_disponibilite"),
        ("Dates disponibles", "admin:pages_disponibilitedate_changelist", "pages.view_disponibilitedate"),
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
        for libelle, nom, permission in liens:
            if permission and not user.has_perm(permission):
                continue
            try:
                url = reverse(nom)
            except NoReverseMatch:
                continue
            # Le tableau de bord n'est actif que sur sa propre page, les autres aussi sur leurs sous-pages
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
    lundi = aujourd_hui - timedelta(days=aujourd_hui.weekday())

    contacts_a_traiter = DemandeContact.objects.filter(statut=DemandeContact.Statut.NOUVELLE).count()
    soumissions_a_traiter = DemandeSoumission.objects.filter(statut=DemandeSoumission.Statut.NOUVELLE).count()
    rdv_confirmes = RendezVous.objects.filter(statut=RendezVous.Statut.CONFIRME)
    rdv_semaine = rdv_confirmes.filter(
        debut__date__gte=lundi, debut__date__lt=lundi + timedelta(days=7)
    ).count()

    stats = [
        {
            "titre": "Demandes de contact",
            "valeur": DemandeContact.objects.filter(cree_le__gte=il_y_a_30j).count(),
            "detail": f"{contacts_a_traiter} à traiter",
        },
        {
            "titre": "Demandes de soumission",
            "valeur": DemandeSoumission.objects.filter(cree_le__gte=il_y_a_30j).count(),
            "detail": f"{soumissions_a_traiter} à traiter",
        },
        {
            "titre": "Consultations réservées",
            "valeur": RendezVous.objects.filter(cree_le__gte=il_y_a_30j)
                                        .exclude(statut=RendezVous.Statut.ANNULE).count(),
            "detail": f"{rdv_semaine} cette semaine",
        },
        {
            "titre": "Services actifs",
            "valeur": Service.objects.filter(actif=True).count(),
            "detail": "dans le catalogue",
        },
    ]

    # Activité des 8 dernières semaines : contacts + soumissions + consultations
    semaines = []
    for i in range(7, -1, -1):
        debut = lundi - timedelta(weeks=i)
        fin = debut + timedelta(days=7)
        periode = {"cree_le__date__gte": debut, "cree_le__date__lt": fin}
        nb = (
            DemandeContact.objects.filter(**periode).count()
            + DemandeSoumission.objects.filter(**periode).count()
            + RendezVous.objects.filter(**periode).count()
        )
        semaines.append({"label": f"S{debut.isocalendar().week}", "nb": nb, "actuelle": i == 0})

    maximum = max((s["nb"] for s in semaines), default=0) or 1
    for semaine in semaines:
        semaine["hauteur"] = max(6, round(semaine["nb"] / maximum * 100))

    return {
        "stats": stats,
        "dernieres": DemandeContact.objects.all()[:5],
        "prochains": rdv_confirmes.filter(debut__gte=maintenant).order_by("debut")[:3],
        "semaines": semaines,
    }