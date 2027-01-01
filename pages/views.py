import calendar
import logging
import time
from datetime import datetime, timedelta
from decimal import Decimal

import stripe
from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Prefetch, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.text import slugify
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import CreateView, DetailView, FormView, ListView, TemplateView

from .dates_fr import date_fr, heure_fr, mois_fr
from .diagnostic import recommander
from .forms import (
    DemandeContactForm,
    DemandeSoumissionForm,
    DiagnosticForm,
    InfolettreForm,
    RendezVousForm,
)
from .models import (
    AbonneInfolettre,
    Achat,
    CategorieRessource,
    CategorieService,
    Clientele,
    DemandeContact,
    DemandeSoumission,
    Diagnostic,
    Forfait,
    HistoriqueSoumission,
    Page,
    Parametres,
    Problematique,
    RendezVous,
    Ressource,
    Service,
    TypeForfait,
)
from .reservations import Agenda, horizon_jours

logger = logging.getLogger(__name__)

SIGNATURE = "Partenaire RH et opérations"

FAQ_FORFAITS = [
    (
        "Pourquoi les tarifs sont-ils « sur soumission » ?",
        "Chaque organisation a une réalité différente. Nous préparons une proposition adaptée "
        "à votre taille, à votre besoin et à l'échéancier souhaité.",
    ),
    (
        "Comment se déroule une demande de soumission ?",
        "Vous décrivez votre besoin dans le formulaire et recevez un accusé de réception immédiat. "
        "Nous analysons votre contexte, puis vous envoyons une proposition détaillée par courriel.",
    ),
    (
        "Quelle est la différence entre un projet et l'accompagnement mensuel ?",
        "Un projet répond à un besoin précis, avec un début, une fin et des livrables définis. "
        "L'accompagnement mensuel vous donne un partenaire RH régulier, d'environ 5, 10 ou 15 heures "
        "par mois, pour les suivis courants et les nouveaux besoins.",
    ),
    (
        "Vos services s'adressent-ils aux OBNL ?",
        "Oui. Nous accompagnons les OBNL dans la gestion des employés et des bénévoles, "
        "le suivi des exigences des bailleurs de fonds et la gouvernance.",
    ),
    (
        "Que comprend la consultation gratuite ?",
        "Une rencontre de 30 minutes, en visioconférence ou par téléphone, pour comprendre votre besoin, "
        "vous donner une première orientation et vous présenter notre démarche. Elle est sans engagement. "
        "L'analyse détaillée et la réalisation des travaux font ensuite l'objet d'une proposition.",
    ),
    (
        "Mes renseignements restent-ils confidentiels ?",
        "Oui. Les renseignements que vous nous confiez, ainsi que ceux de vos employés, sont traités de "
        "façon confidentielle et utilisés uniquement pour réaliser votre mandat. Les détails figurent dans "
        "notre politique de confidentialité.",
    ),
    (
        "Vos services remplacent-ils un avis juridique ?",
        "Non. Nous vous accompagnons dans la gestion et la structuration de vos ressources humaines et de "
        "vos opérations, mais nos services ne remplacent pas un avis juridique. Lorsque votre situation le "
        "demande, nous vous recommandons de consulter un avocat ou un autre professionnel habilité.",
    ),
]

CONDITIONS_FORFAITS = [
    (
        "Heures non utilisées",
        "Le forfait est facturé selon le nombre d'heures prévu. Si le travail demande moins de temps, "
        "les heures non utilisées sont conservées en banque à votre nom.",
    ),
    (
        "Heures supplémentaires",
        "Les heures qui dépassent le forfait sont facturées séparément, selon les modalités de votre entente.",
    ),
    (
        "Modification du forfait",
        "Une fois l'entente signée et en vigueur, le forfait ne peut pas être modifié en cours de contrat.",
    ),
    (
        "Délai de réponse et suivi",
        "Chaque forfait comprend un délai de réponse garanti pour la remise des livrables, précisé dans "
        "votre entente. Des rencontres de suivi permettent de confirmer certains points et de faire le "
        "point sur l'avancement des dossiers.",
    ),
]


def courriel_equipe():
    return Parametres.charger().courriel_notifications or settings.COURRIEL_EQUIPE


def sujet(texte):
    # Retire les retours à la ligne pour empêcher l'injection d'en-têtes
    return " ".join(str(texte).split())[:200]


def envoyer_courriel(objet, message, destinataires, reference):
    destinataires = [d for d in destinataires if d]
    if not destinataires:
        return
    try:
        send_mail(
            subject=sujet(objet),
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=destinataires,
        )
    except Exception:
        logger.exception("Échec de l'envoi du courriel pour %s", reference)


def url_absolue(chemin):
    """Lien complet construit avec SITE_URL, jamais avec l'en-tête Host envoyé par le visiteur."""
    return f"{settings.SITE_URL}{chemin}"


def compter_tentative(request, nom, limite, fenetre=60 * 60):
    """Compte une tentative par adresse IP. Retourne False si la limite est atteinte."""
    ip = request.META.get("REMOTE_ADDR", "inconnue")
    cle = f"limite:{nom}:{ip}"
    maintenant = time.time()
    compte, debut = cache.get(cle, (0, maintenant))
    if compte >= limite:
        return False
    restant = max(1, int(fenetre - (maintenant - debut)))
    cache.set(cle, (compte + 1, debut), restant)
    return True


class LimiteEnvoisMixin:
    """Limite le nombre d'envois d'un formulaire par adresse IP, pour éviter l'abus des courriels."""

    limite_envois = 5
    fenetre_envois = 60 * 60
    nom_limite = "formulaire"
    message_limite = (
        "Vous avez envoyé plusieurs demandes récemment. "
        "Veuillez réessayer plus tard ou nous joindre par téléphone."
    )

    def post(self, request, *args, **kwargs):
        if not compter_tentative(request, self.nom_limite, self.limite_envois, self.fenetre_envois):
            self.object = None
            form = self.get_form()
            form.add_error(None, self.message_limite)
            return self.form_invalid(form)
        return super().post(request, *args, **kwargs)


# =============================================================================
# Pages de contenu
# =============================================================================

class AccueilView(TemplateView):
    template_name = "pages/accueil.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["categories"] = CategorieService.objects.filter(actif=True)[:3]
        return context


class AProposView(TemplateView):
    template_name = "pages/a_propos.html"


class ServicesView(ListView):
    template_name = "pages/services.html"
    context_object_name = "categories"

    def get_services(self):
        services = Service.objects.filter(actif=True)
        clientele = self.request.GET.get("clientele")
        if clientele in (Clientele.PME, Clientele.OBNL):
            services = services.filter(clientele__in=[clientele, Clientele.COMMUNE])
        q = self.request.GET.get("q", "").strip()[:100]
        if q:
            services = services.filter(
                Q(nom__icontains=q) | Q(description__icontains=q) | Q(problematique__icontains=q)
            )
        return services

    def get_queryset(self):
        services = self.get_services()
        self.toutes_categories = (
            CategorieService.objects.filter(actif=True, services__in=services)
            .distinct()
            .prefetch_related(Prefetch("services", queryset=services, to_attr="services_filtres"))
        )
        self.categorie_active = self.request.GET.get("categorie", "")[:60]
        if self.categorie_active:
            return self.toutes_categories.filter(slug=self.categorie_active)
        return self.toutes_categories

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        q = self.request.GET.get("q", "").strip()[:100]
        context["clientele"] = self.request.GET.get("clientele", "")
        context["q"] = q
        context["categorie_active"] = self.categorie_active
        context["toutes_categories"] = self.toutes_categories
        # Sans catégorie choisie ni recherche : grille des catégories avec images
        context["vue_cartes"] = not (self.categorie_active or q)
        return context


class ServiceDetailView(DetailView):
    template_name = "pages/service_detail.html"
    context_object_name = "service"

    def get_queryset(self):
        return Service.objects.filter(actif=True, categorie__actif=True).select_related("categorie")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        service = self.object
        context["services_lies"] = (
            Service.objects.filter(categorie=service.categorie, actif=True).exclude(pk=service.pk)[:3]
        )
        context["forfaits"] = service.forfaits.filter(actif=True)
        return context


class ForfaitsView(TemplateView):
    template_name = "pages/forfaits.html"

    @staticmethod
    def _intervention(type_forfait):
        if type_forfait is None:
            return ""
        nom = type_forfait.nom.lower()
        if "ponctuel" in nom:
            return DemandeSoumission.Intervention.PONCTUELLE
        if "mensuel" in nom:
            return DemandeSoumission.Intervention.MENSUEL
        return DemandeSoumission.Intervention.PROJET

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        types = list(
            TypeForfait.objects.prefetch_related(
                Prefetch("forfaits", queryset=Forfait.objects.filter(actif=True), to_attr="forfaits_actifs")
            )
        )

        slug = self.request.GET.get("type")
        selection = next((t for t in types if t.slug == slug), None)
        if selection is None:
            selection = next((t for t in types if t.mis_en_avant), types[0] if types else None)

        forfaits = selection.forfaits_actifs if selection else []

        prestations = []
        for forfait in forfaits:
            for prestation in forfait.liste_prestations():
                if prestation not in prestations:
                    prestations.append(prestation)
        comparaison = [
            (prestation, [prestation in f.liste_prestations() for f in forfaits])
            for prestation in prestations
        ]

        context.update({
            "types": types,
            "selection": selection,
            "forfaits": forfaits,
            "comparaison": comparaison,
            "autres_types": [t for t in types if t != selection],
            "intervention": self._intervention(selection),
            "conditions": CONDITIONS_FORFAITS,
            "faq": FAQ_FORFAITS,
        })
        return context


class MissionsView(TemplateView):
    template_name = "pages/missions.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        problematiques = Problematique.objects.filter(actif=True).prefetch_related(
            Prefetch("services", queryset=Service.objects.filter(actif=True))
        )
        context["problematiques_pme"] = problematiques.filter(clientele=Clientele.PME)
        context["problematiques_obnl"] = problematiques.filter(clientele=Clientele.OBNL)
        return context


class RessourcesView(ListView):
    template_name = "pages/ressources.html"
    context_object_name = "ressources"
    paginate_by = 8

    def get_queryset(self):
        base = Ressource.objects.filter(publie=True).select_related("categorie")
        self.categorie_active = self.request.GET.get("categorie", "")[:60]
        self.q = self.request.GET.get("q", "").strip()[:100]
        self.filtre = bool(self.categorie_active or self.q)

        # Sans filtre, la ressource la plus récente passe « À la une » et sort de la liste
        queryset = base
        self.a_la_une = None
        if not self.filtre:
            self.a_la_une = base.first()
            if self.a_la_une:
                queryset = queryset.exclude(pk=self.a_la_une.pk)

        if self.categorie_active:
            queryset = queryset.filter(categorie__slug=self.categorie_active)
        if self.q:
            queryset = queryset.filter(
                Q(titre__icontains=self.q) | Q(resume__icontains=self.q) | Q(contenu__icontains=self.q)
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["a_la_une"] = self.a_la_une if context["page_obj"].number == 1 else None
        context["q"] = self.q
        context["filtre"] = self.filtre
        context["categorie_active"] = self.categorie_active
        context["categories"] = (
            CategorieRessource.objects
            .annotate(nb=Count("ressources", filter=Q(ressources__publie=True)))
            .filter(nb__gt=0)
        )
        params = self.request.GET.copy()
        params.pop("page", None)
        context["params_pagination"] = params.urlencode()
        return context


class RessourceDetailView(DetailView):
    template_name = "pages/ressource_detail.html"
    context_object_name = "ressource"

    def get_queryset(self):
        return Ressource.objects.filter(publie=True).select_related("categorie")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        ressource = self.object
        context["blocs"] = ressource.blocs()
        context["service_lie"] = ressource.services.filter(actif=True).first()
        context["a_lire_aussi"] = (
            Ressource.objects.filter(publie=True, categorie=ressource.categorie).exclude(pk=ressource.pk)[:3]
        )
        context["paiements_actifs"] = settings.PAIEMENTS_ACTIFS
        context["paiement"] = self.request.GET.get("paiement", "")[:20]
        return context


class PageView(DetailView):
    template_name = "pages/page.html"
    context_object_name = "page"

    def get_queryset(self):
        return Page.objects.filter(publie=True)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["blocs"] = self.object.blocs()
        return context


# =============================================================================
# Contact
# =============================================================================

class ContactView(LimiteEnvoisMixin, CreateView):
    nom_limite = "contact"
    model = DemandeContact
    form_class = DemandeContactForm
    template_name = "pages/contact.html"
    success_url = reverse_lazy("contact_merci")

    def form_valid(self, form):
        if form.est_spam():
            return redirect(self.success_url)

        demande = form.save(commit=False)
        demande.consentement_le = timezone.now()
        demande.save()
        self.request.session["demande_contact_id"] = demande.pk

        envoyer_courriel(
            f"Nous avons bien reçu votre message ({demande.numero})",
            (
                f"Bonjour {demande.nom},\n\n"
                f"Merci d'avoir écrit à {SIGNATURE}. Nous avons bien reçu votre message "
                "et nous vous répondrons rapidement.\n\n"
                f"Numéro de votre demande : {demande.numero}\n\n"
                f"{SIGNATURE}"
            ),
            [demande.courriel],
            demande.numero,
        )
        envoyer_courriel(
            f"Nouveau message : {demande.nom} ({demande.numero})",
            (
                f"{demande.nom} · {demande.courriel}\n"
                f"Type d'organisation : {demande.get_type_organisation_display()}\n\n"
                f"{demande.description}"
            ),
            [courriel_equipe()],
            demande.numero,
        )
        return redirect(self.success_url)


class ContactMerciView(TemplateView):
    template_name = "pages/contact_merci.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pk = self.request.session.get("demande_contact_id")
        context["demande"] = DemandeContact.objects.filter(pk=pk).first() if pk else None
        return context


# =============================================================================
# Consultation gratuite
# =============================================================================

class ConsultationView(LimiteEnvoisMixin, CreateView):
    nom_limite = "consultation"
    model = RendezVous
    form_class = RendezVousForm
    template_name = "pages/consultation.html"
    success_url = reverse_lazy("consultation_merci")

    @staticmethod
    def _lire_date(texte, fmt):
        try:
            return datetime.strptime(texte, fmt).date()
        except (TypeError, ValueError):
            return None

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        aujourd_hui = timezone.localdate()
        premier_min = aujourd_hui.replace(day=1)
        premier_max = (aujourd_hui + timedelta(days=horizon_jours())).replace(day=1)

        jour = self._lire_date(self.request.GET.get("jour"), "%Y-%m-%d")
        premier = self._lire_date(self.request.GET.get("mois"), "%Y-%m")
        if premier is None:
            premier = jour.replace(day=1) if jour else premier_min
        premier = min(max(premier, premier_min), premier_max)

        semaines_dates = calendar.Calendar(firstweekday=0).monthdatescalendar(premier.year, premier.month)
        agenda = Agenda(semaines_dates[0][0], semaines_dates[-1][-1])
        creneaux_par_jour = {
            d: agenda.creneaux(d)
            for semaine in semaines_dates
            for d in semaine
            if d.month == premier.month
        }
        jours_dispo = [d for d, creneaux in sorted(creneaux_par_jour.items()) if creneaux]

        if jour not in jours_dispo:
            jour = jours_dispo[0] if jours_dispo else None

        mois_txt = premier.strftime("%Y-%m")
        context["semaines"] = [
            [
                {
                    "dans_mois": d.month == premier.month,
                    "numero": d.day,
                    "dispo": d in jours_dispo,
                    "selection": d == jour,
                    "url": f"?mois={mois_txt}&jour={d:%Y-%m-%d}#moment",
                }
                for d in semaine
            ]
            for semaine in semaines_dates
        ]
        context["mois_libelle"] = mois_fr(premier.year, premier.month)

        precedent = (premier - timedelta(days=1)).replace(day=1)
        suivant = (premier + timedelta(days=32)).replace(day=1)
        context["mois_precedent"] = f"?mois={precedent:%Y-%m}" if precedent >= premier_min else ""
        context["mois_suivant"] = f"?mois={suivant:%Y-%m}" if suivant <= premier_max else ""

        context["jour"] = jour
        context["jour_libelle"] = date_fr(jour).capitalize() if jour else ""
        context["creneaux"] = [
            {
                "valeur": t.isoformat(),
                "heure": heure_fr(t),
                "libelle": f"{date_fr(t.date(), avec_jour=False)} à {heure_fr(t)}",
            }
            for t in creneaux_par_jour.get(jour, [])
        ]

        choisi = self.request.POST.get("creneau", "")
        context["creneau_choisi"] = choisi
        context["libelle_choisi"] = next(
            (c["libelle"] for c in context["creneaux"] if c["valeur"] == choisi), ""
        )
        return context

    def form_valid(self, form):
        if form.est_spam():
            return redirect(self.success_url)

        rdv = form.save(commit=False)
        rdv.debut = form.cleaned_data["creneau"]
        rdv.consentement_le = timezone.now()
        try:
            # Le champ unique plage_reservee bloque une double réservation simultanée
            with transaction.atomic():
                rdv.save()
        except IntegrityError:
            form.add_error("creneau", "Ce moment vient d'être réservé. Choisissez-en un autre.")
            return self.form_invalid(form)

        self.request.session["rendezvous_id"] = rdv.pk
        self._envoyer_courriels(rdv)
        return redirect(self.success_url)

    def _envoyer_courriels(self, rdv):
        lien_annulation = url_absolue(reverse("consultation_annuler", args=[rdv.jeton]))
        if rdv.mode == RendezVous.Mode.VISIO:
            precision = "Le lien de visioconférence vous sera envoyé avant la rencontre."
        else:
            precision = f"Nous vous appellerons au {rdv.telephone}."

        envoyer_courriel(
            f"Consultation confirmée : {rdv.quand}",
            (
                f"Bonjour {rdv.nom},\n\n"
                "Votre consultation gratuite de 30 minutes est confirmée.\n\n"
                f"Quand : {rdv.quand} (heure de l'Est)\n"
                f"Mode : {rdv.get_mode_display()}\n"
                f"Numéro : {rdv.numero}\n\n"
                f"{precision}\n\n"
                f"Besoin de modifier ou d'annuler ? {lien_annulation}\n\n"
                f"Au plaisir de vous parler,\n{SIGNATURE}"
            ),
            [rdv.courriel],
            rdv.numero,
        )
        envoyer_courriel(
            f"Nouvelle consultation : {rdv.organisation} · {rdv.quand}",
            (
                f"{rdv.nom} · {rdv.courriel} · {rdv.telephone or 'pas de téléphone'}\n"
                f"{rdv.organisation} ({rdv.type_organisation})\n"
                f"{rdv.quand} · {rdv.get_mode_display()}\n\n"
                f"Besoin : {rdv.besoin or '(non précisé)'}"
            ),
            [courriel_equipe()],
            rdv.numero,
        )


class ConsultationMerciView(TemplateView):
    template_name = "pages/consultation_merci.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pk = self.request.session.get("rendezvous_id")
        context["rdv"] = RendezVous.objects.filter(pk=pk).first() if pk else None
        return context


class AnnulerConsultationView(TemplateView):
    template_name = "pages/consultation_annuler.html"
    http_method_names = ["get", "post"]

    def dispatch(self, request, *args, **kwargs):
        self.rdv = get_object_or_404(RendezVous, jeton=kwargs["jeton"])
        return super().dispatch(request, *args, **kwargs)

    def annulable(self):
        return self.rdv.statut == RendezVous.Statut.CONFIRME and self.rdv.debut > timezone.now()

    def post(self, request, *args, **kwargs):
        if self.annulable():
            self.rdv.statut = RendezVous.Statut.ANNULE
            self.rdv.save(update_fields=["statut"])
            envoyer_courriel(
                f"Consultation annulée : {self.rdv.organisation} · {self.rdv.quand}",
                f"{self.rdv.nom} ({self.rdv.courriel}) a annulé sa consultation du {self.rdv.quand}.",
                [courriel_equipe()],
                self.rdv.numero,
            )
        return redirect(request.path)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["rdv"] = self.rdv
        context["annulable"] = self.annulable()
        return context


# =============================================================================
# Diagnostic (non lié sur le site pour l'instant)
# =============================================================================

class DiagnosticView(LimiteEnvoisMixin, CreateView):
    nom_limite = "diagnostic"
    model = Diagnostic
    form_class = DiagnosticForm
    template_name = "pages/diagnostic.html"

    def get_initial(self):
        initial = super().get_initial()
        type_organisation = self.request.GET.get("type")
        if type_organisation in (Clientele.PME, Clientele.OBNL):
            initial["type_organisation"] = type_organisation
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["etape_depart"] = 1 if "type_organisation" in self.get_initial() else 0
        context["etapes"] = range(5)
        return context

    def form_valid(self, form):
        diagnostic = form.save()
        services, type_forfait = recommander(diagnostic)
        diagnostic.services.set(services)
        diagnostic.type_forfait = type_forfait
        diagnostic.save(update_fields=["type_forfait"])

        envoyer_courriel(
            f"Nouveau diagnostic : {diagnostic.resume}",
            (
                "Un visiteur vient de compléter le diagnostic.\n\n"
                f"Organisation : {diagnostic.get_type_organisation_display()} ({diagnostic.get_taille_display()})\n"
                f"Besoin : {diagnostic.get_besoin_display()}\n"
                f"Intervention : {diagnostic.get_intervention_display()}\n"
                f"Échéance : {diagnostic.get_echeance_display()}\n\n"
                f"Services recommandés : {', '.join(s.nom for s in services) or 'aucun'}\n"
                f"Formule suggérée : {type_forfait.nom if type_forfait else 'aucune'}"
            ),
            [courriel_equipe()],
            f"diagnostic {diagnostic.pk}",
        )
        return redirect("diagnostic_resultat", jeton=diagnostic.jeton)


class DiagnosticResultatView(DetailView):
    model = Diagnostic
    template_name = "pages/diagnostic_resultat.html"
    context_object_name = "diagnostic"
    slug_field = "jeton"
    slug_url_kwarg = "jeton"

    def get_queryset(self):
        return Diagnostic.objects.select_related("type_forfait")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["services"] = self.object.services.select_related("categorie")
        return context


# =============================================================================
# Demande de soumission
# =============================================================================

class SoumissionView(LimiteEnvoisMixin, CreateView):
    nom_limite = "soumission"
    model = DemandeSoumission
    form_class = DemandeSoumissionForm
    template_name = "pages/soumission.html"
    success_url = reverse_lazy("soumission_merci")

    def get_initial(self):
        initial = super().get_initial()
        slug = self.request.GET.get("service", "")[:220]
        if slug:
            service = Service.objects.filter(slug=slug, actif=True).first()
            if service:
                initial["service"] = service
        intervention = self.request.GET.get("intervention")
        if intervention in DemandeSoumission.Intervention.values:
            initial["intervention"] = intervention
        type_organisation = self.request.GET.get("type")
        if type_organisation in DemandeSoumission.TypeOrganisation.values:
            initial["type_organisation"] = type_organisation
        return initial

    def form_valid(self, form):
        if form.est_spam():
            return redirect(self.success_url)

        demande = form.save(commit=False)
        demande.consentement_le = timezone.now()
        fichier = form.cleaned_data.get("fichier")
        if fichier:
            demande.nom_fichier = fichier.name[:255]

        with transaction.atomic():
            demande.save()
            form.save_m2m()
            HistoriqueSoumission.objects.create(soumission=demande, statut=demande.statut)

        self.request.session["soumission_id"] = demande.pk
        self._envoyer_courriels(demande)
        return redirect(self.success_url)

    def _envoyer_courriels(self, demande):
        service = demande.service.nom if demande.service else "Non précisé"
        autres = ", ".join(s.nom for s in demande.autres_services.all()) or "aucun"

        envoyer_courriel(
            f"Nous avons bien reçu votre demande de soumission ({demande.numero})",
            (
                f"Bonjour {demande.nom},\n\n"
                "Merci pour votre demande de soumission. Nous analysons votre besoin "
                "et revenons vers vous avec une proposition par courriel.\n\n"
                f"Numéro : {demande.numero}\n"
                f"Service : {service}\n"
                f"Type d'intervention : {demande.get_intervention_display()}\n\n"
                f"{SIGNATURE}"
            ),
            [demande.courriel],
            demande.numero,
        )
        envoyer_courriel(
            f"Nouvelle soumission : {demande.organisation} ({demande.numero})",
            (
                f"{demande.nom} · {demande.courriel} · {demande.telephone}\n"
                f"{demande.organisation} ({demande.type_organisation}, {demande.nb_personnes} personnes)\n"
                f"Secteur : {demande.get_secteur_display() or 'non précisé'}\n\n"
                f"Service : {service}\n"
                f"Autres services : {autres}\n"
                f"Intervention : {demande.get_intervention_display()}\n"
                f"Urgence : {demande.get_urgence_display()}\n"
                f"Échéancier : {demande.echeancier or 'non précisé'}\n"
                f"Budget : {demande.get_budget_display() or 'non précisé'}\n"
                f"Provenance : {demande.get_provenance_display() or 'non précisée'}\n"
                f"Pièce jointe : {demande.nom_fichier or 'aucune'}\n\n"
                f"{demande.description}"
            ),
            [courriel_equipe()],
            demande.numero,
        )


class SoumissionMerciView(TemplateView):
    template_name = "pages/soumission_merci.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pk = self.request.session.get("soumission_id")
        context["demande"] = (
            DemandeSoumission.objects.select_related("service").filter(pk=pk).first() if pk else None
        )
        return context


# =============================================================================
# Infolettre (double confirmation)
# =============================================================================

class InfolettreView(LimiteEnvoisMixin, FormView):
    nom_limite = "infolettre"
    template_name = "pages/infolettre.html"
    form_class = InfolettreForm
    success_url = reverse_lazy("infolettre_merci")

    def form_valid(self, form):
        if form.est_spam():
            return redirect(self.success_url)

        courriel = form.cleaned_data["courriel"].strip().lower()
        try:
            abonne, _ = AbonneInfolettre.objects.get_or_create(
                courriel=courriel, defaults={"consentement_le": timezone.now()}
            )
        except IntegrityError:
            abonne = AbonneInfolettre.objects.get(courriel=courriel)

        # Même réponse qu'il soit déjà abonné ou non : personne ne peut deviner qui est inscrit
        if not abonne.actif:
            abonne.consentement_le = timezone.now()
            abonne.desabonne_le = None
            abonne.save(update_fields=["consentement_le", "desabonne_le"])
            lien = url_absolue(reverse("infolettre_confirmer", args=[abonne.jeton]))
            envoyer_courriel(
                "Confirmez votre inscription à l'infolettre",
                (
                    "Bonjour,\n\n"
                    f"Pour recevoir les conseils RH de {SIGNATURE} une fois par mois, "
                    f"confirmez votre inscription :\n{lien}\n\n"
                    "Si vous n'avez rien demandé, ignorez simplement ce courriel.\n\n"
                    f"{SIGNATURE}"
                ),
                [abonne.courriel],
                f"infolettre {abonne.pk}",
            )
        return redirect(self.success_url)


class InfolettreMerciView(TemplateView):
    template_name = "pages/infolettre_message.html"
    extra_context = {
        "titre": "Vérifiez votre boîte courriel",
        "texte": "Nous venons de vous envoyer un lien pour confirmer votre inscription. "
                 "Pensez à regarder dans vos courriers indésirables.",
    }


class InfolettreConfirmerView(TemplateView):
    template_name = "pages/infolettre_message.html"
    extra_context = {
        "titre": "Inscription confirmée",
        "texte": "Merci ! Vous recevrez nos conseils RH et administratifs une fois par mois.",
        "succes": True,
    }

    def get(self, request, *args, **kwargs):
        abonne = get_object_or_404(AbonneInfolettre, jeton=kwargs["jeton"])
        if not abonne.actif:
            abonne.actif = True
            abonne.confirme_le = timezone.now()
            abonne.desabonne_le = None
            abonne.save(update_fields=["actif", "confirme_le", "desabonne_le"])
        return super().get(request, *args, **kwargs)


class InfolettreDesabonnerView(TemplateView):
    template_name = "pages/infolettre_desabonner.html"
    http_method_names = ["get", "post"]

    def dispatch(self, request, *args, **kwargs):
        self.abonne = get_object_or_404(AbonneInfolettre, jeton=kwargs["jeton"])
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        if self.abonne.actif:
            self.abonne.actif = False
            self.abonne.desabonne_le = timezone.now()
            self.abonne.save(update_fields=["actif", "desabonne_le"])
        return redirect(request.path)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["abonne"] = self.abonne
        return context


# =============================================================================
# Ventes de ressources (Stripe Checkout)
# =============================================================================

class AcheterRessourceView(View):
    http_method_names = ["post"]
    limite_achats = 10

    def post(self, request, slug):
        if not settings.PAIEMENTS_ACTIFS:
            raise Http404
        ressource = get_object_or_404(Ressource, slug=slug, publie=True, est_payante=True, prix__isnull=False)

        # Chaque clic crée une session Stripe : on bloque les robots qui cliquent en boucle
        if not compter_tentative(request, "achat", self.limite_achats):
            return redirect(f"{ressource.get_absolute_url()}?paiement=limite")

        parametres = {
            "mode": "payment",
            "locale": "fr-CA",
            "line_items": [{
                "quantity": 1,
                "price_data": {
                    "currency": settings.STRIPE_DEVISE,
                    "unit_amount": ressource.prix_en_cents,
                    "product_data": {"name": ressource.titre[:250]},
                },
            }],
            "success_url": url_absolue(reverse("achat_merci")) + "?session_id={CHECKOUT_SESSION_ID}",
            "cancel_url": url_absolue(ressource.get_absolute_url()) + "?paiement=annule",
            "metadata": {"ressource_id": str(ressource.pk)},
        }
        if settings.STRIPE_TAXES_AUTO:
            parametres["automatic_tax"] = {"enabled": True}
            parametres["billing_address_collection"] = "required"

        try:
            session = stripe.checkout.Session.create(api_key=settings.STRIPE_SECRET_KEY, **parametres)
        except stripe.StripeError:
            logger.exception("Création de la session Stripe impossible pour la ressource %s", ressource.pk)
            return redirect(f"{ressource.get_absolute_url()}?paiement=erreur")

        Achat.objects.create(
            ressource=ressource,
            montant=ressource.prix,
            devise=settings.STRIPE_DEVISE,
            stripe_session=session.id,
        )
        return redirect(session.url)


class AchatMerciView(TemplateView):
    template_name = "pages/achat_merci.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        session_id = self.request.GET.get("session_id", "")[:255]
        context["achat"] = (
            Achat.objects.select_related("ressource").filter(stripe_session=session_id).first()
            if session_id else None
        )
        return context


@method_decorator(csrf_exempt, name="dispatch")
class StripeWebhookView(View):
    """Seule source de vérité du paiement : la signature Stripe est vérifiée à chaque appel."""

    http_method_names = ["post"]

    def post(self, request):
        if not settings.PAIEMENTS_ACTIFS:
            raise Http404
        try:
            evenement = stripe.Webhook.construct_event(
                request.body,
                request.META.get("HTTP_STRIPE_SIGNATURE", ""),
                settings.STRIPE_WEBHOOK_SECRET,
            )
        except (ValueError, stripe.SignatureVerificationError):
            return HttpResponse(status=400)

        type_evenement = evenement["type"]
        objet = evenement["data"]["object"]

        if type_evenement in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
            if objet.get("payment_status") == "paid":
                self._confirmer(objet)
        elif type_evenement in ("checkout.session.expired", "checkout.session.async_payment_failed"):
            Achat.objects.filter(stripe_session=objet["id"], statut=Achat.Statut.EN_ATTENTE).update(
                statut=Achat.Statut.ECHOUE
            )
        elif type_evenement == "charge.refunded" and objet.get("refunded"):
            Achat.objects.filter(stripe_paiement=objet.get("payment_intent") or "").update(
                statut=Achat.Statut.REMBOURSE
            )

        return HttpResponse(status=200)

    def _confirmer(self, session):
        details = session.get("customer_details") or {}
        with transaction.atomic():
            achat = (
                Achat.objects.select_for_update().select_related("ressource")
                .filter(stripe_session=session["id"]).first()
            )
            # Stripe peut envoyer le même événement plusieurs fois
            if achat is None or achat.statut == Achat.Statut.PAYE:
                return
            achat.marquer_paye(
                courriel=details.get("email") or "",
                nom=details.get("name") or "",
                montant_total=Decimal(session.get("amount_total") or 0) / 100,
                paiement=session.get("payment_intent") or "",
            )
            transaction.on_commit(lambda: self._envoyer_courriels(achat))

    @staticmethod
    def _envoyer_courriels(achat):
        lien = url_absolue(achat.get_lien_telechargement())
        echeance = date_fr(timezone.localtime(achat.expire_le).date(), avec_jour=False)
        salutation = f"Bonjour {achat.nom}," if achat.nom else "Bonjour,"

        envoyer_courriel(
            f"Votre achat : {achat.ressource.titre} ({achat.numero})",
            (
                f"{salutation}\n\n"
                f"Merci pour votre achat. Voici votre lien de téléchargement :\n{lien}\n\n"
                f"Ce lien est personnel. Il est valide jusqu'au {echeance}, "
                f"pour {Achat.TELECHARGEMENTS_MAX} téléchargements.\n\n"
                f"Numéro de commande : {achat.numero}\n"
                f"Montant payé : {achat.afficher_montant()}\n"
                "Votre reçu vous est envoyé séparément par Stripe.\n\n"
                f"{SIGNATURE}"
            ),
            [achat.courriel],
            achat.numero,
        )
        envoyer_courriel(
            f"Nouvelle vente : {achat.ressource.titre} ({achat.numero})",
            (
                f"{achat.nom or 'Client'} · {achat.courriel}\n"
                f"Ressource : {achat.ressource.titre}\n"
                f"Montant payé : {achat.afficher_montant()}"
            ),
            [courriel_equipe()],
            achat.numero,
        )


class TelechargerAchatView(View):
    http_method_names = ["get"]

    def get(self, request, jeton):
        achat = get_object_or_404(Achat.objects.select_related("ressource"), jeton=jeton)
        fichier = achat.ressource.fichier_vendu

        # Incrément atomique : deux clics simultanés ne dépassent pas la limite
        autorise = achat.lien_valide and fichier and Achat.objects.filter(
            pk=achat.pk, telechargements__lt=Achat.TELECHARGEMENTS_MAX
        ).update(telechargements=F("telechargements") + 1)

        if not autorise:
            return render(request, "pages/achat_expire.html", {"achat": achat}, status=410)

        extension = fichier.name.rsplit(".", 1)[-1].lower()
        reponse = FileResponse(
            fichier.open("rb"),
            as_attachment=True,
            filename=f"{slugify(achat.ressource.titre)[:80] or 'ressource'}.{extension}",
        )
        reponse["Cache-Control"] = "private, no-store"
        reponse["X-Robots-Tag"] = "noindex"
        return reponse