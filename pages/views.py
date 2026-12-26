import calendar
import logging
from datetime import datetime, timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.generic import CreateView, DetailView, ListView, TemplateView

from .dates_fr import date_fr, heure_fr, mois_fr
from .diagnostic import recommander
from .forms import DemandeContactForm, DemandeSoumissionForm, DiagnosticForm, RendezVousForm
from .models import (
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


# --- Outils pour les courriels -------------------------------------------

def courriel_equipe():
    # Adresse définie dans Paramètres (admin), sinon celle de settings.py
    return Parametres.charger().courriel_notifications or settings.COURRIEL_EQUIPE


def sujet(texte):
    # Retire les retours à la ligne : empêche l'injection d'en-têtes dans le courriel
    return " ".join(str(texte).split())[:200]


def envoyer_courriel(objet, message, destinataires, reference):
    # Une panne d'envoi ne doit jamais bloquer l'enregistrement d'une demande
    try:
        send_mail(
            subject=sujet(objet),
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=destinataires,
        )
    except Exception:
        logger.exception("Échec de l'envoi du courriel pour %s", reference)


# --- Pages de contenu -----------------------------------------------------

class AccueilView(TemplateView):
    """Page d'accueil : domaines d'intervention et aperçu des forfaits."""
    template_name = "pages/accueil.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["categories"] = CategorieService.objects.filter(actif=True)
        context["types_forfaits"] = TypeForfait.objects.all()
        return context


class ServicesView(ListView):
    """Catalogue des services, groupés par catégorie, avec filtre PME / OBNL et recherche."""
    template_name = "pages/services.html"
    context_object_name = "categories"

    def get_services(self):
        services = Service.objects.filter(actif=True)
        clientele = self.request.GET.get("clientele")
        if clientele in (Clientele.PME, Clientele.OBNL):
            # Un service « PME et OBNL » apparaît dans les deux filtres
            services = services.filter(clientele__in=[clientele, Clientele.COMMUNE])
        q = self.request.GET.get("q", "").strip()[:100]
        if q:
            services = services.filter(
                Q(nom__icontains=q) | Q(description__icontains=q) | Q(problematique__icontains=q)
            )
        return services

    def get_queryset(self):
        # Seules les catégories qui contiennent au moins un service filtré sont affichées
        services = self.get_services()
        return (
            CategorieService.objects.filter(actif=True, services__in=services)
            .distinct()
            .prefetch_related(Prefetch("services", queryset=services, to_attr="services_filtres"))
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["clientele"] = self.request.GET.get("clientele", "")
        context["q"] = self.request.GET.get("q", "").strip()[:100]
        return context


class ServiceDetailView(DetailView):
    """Fiche d'un service : description, livrables, services liés et forfaits qui l'incluent."""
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
    """Forfaits par type (onglets) avec tableau comparatif des prestations."""
    template_name = "pages/forfaits.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        types = list(
            TypeForfait.objects.prefetch_related(
                Prefetch("forfaits", queryset=Forfait.objects.filter(actif=True), to_attr="forfaits_actifs")
            )
        )

        # Onglet choisi : ?type=slug, sinon le type mis en avant, sinon le premier
        slug = self.request.GET.get("type")
        selection = next((t for t in types if t.slug == slug), None)
        if selection is None:
            selection = next((t for t in types if t.mis_en_avant), types[0] if types else None)

        forfaits = selection.forfaits_actifs if selection else []

        # Tableau comparatif : une ligne par prestation, cochée pour chaque forfait qui l'inclut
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
        })
        return context


class MissionsView(TemplateView):
    """Espaces PME et OBNL : chaque problématique et les services qui y répondent."""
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
    """Liste des ressources avec recherche, filtre par catégorie et article « À la une »."""
    template_name = "pages/ressources.html"
    context_object_name = "ressources"
    paginate_by = 8

    def get_queryset(self):
        base = Ressource.objects.filter(publie=True).select_related("categorie")
        self.categorie_active = self.request.GET.get("categorie", "")[:60]
        self.q = self.request.GET.get("q", "").strip()[:100]
        self.filtre = bool(self.categorie_active or self.q)

        # Sans filtre, la ressource la plus récente va « À la une » et sort de la liste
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
        # Garde les filtres actifs dans les liens de pagination
        params = self.request.GET.copy()
        params.pop("page", None)
        context["params_pagination"] = params.urlencode()
        return context


class RessourceDetailView(DetailView):
    """Article ou guide : contenu découpé en blocs, service lié et suggestions de lecture."""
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
        return context


# --- Contact --------------------------------------------------------------

class ContactView(CreateView):
    """Formulaire « Écrire un message » : enregistre la demande et envoie deux courriels."""
    model = DemandeContact
    form_class = DemandeContactForm
    template_name = "pages/contact.html"
    success_url = reverse_lazy("contact_merci")

    def form_valid(self, form):
        # Champ caché rempli = robot : on simule un succès sans rien enregistrer
        if form.est_spam():
            return redirect(self.success_url)

        demande = form.save(commit=False)
        demande.consentement_le = timezone.now()  # Preuve du consentement (Loi 25)
        demande.save()
        self.request.session["demande_contact_id"] = demande.pk

        envoyer_courriel(
            f"Nous avons bien reçu votre message ({demande.numero})",
            (
                f"Bonjour {demande.nom},\n\n"
                f"Merci d'avoir écrit à {SIGNATURE}. "
                f"Nous avons bien reçu votre message « {demande.objet} » "
                "et nous vous répondrons rapidement.\n\n"
                f"Numéro de votre demande : {demande.numero}\n\n"
                f"{SIGNATURE}"
            ),
            [demande.courriel],
            demande.numero,
        )
        envoyer_courriel(
            f"Nouveau message : {demande.organisation} ({demande.numero})",
            (
                f"{demande.nom} · {demande.courriel} · {demande.telephone or 'pas de téléphone'}\n"
                f"{demande.organisation} ({demande.type_organisation})\n\n"
                f"Objet : {demande.objet}\n\n{demande.description}"
            ),
            [courriel_equipe()],
            demande.numero,
        )
        return redirect(self.success_url)


class ContactMerciView(TemplateView):
    """Confirmation après l'envoi d'un message (la demande est retrouvée par la session)."""
    template_name = "pages/contact_merci.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pk = self.request.session.get("demande_contact_id")
        context["demande"] = DemandeContact.objects.filter(pk=pk).first() if pk else None
        return context


# --- Consultation gratuite ------------------------------------------------

class ConsultationView(CreateView):
    """Réservation d'une consultation : calendrier du mois, plages libres et coordonnées."""
    model = RendezVous
    form_class = RendezVousForm
    template_name = "pages/consultation.html"
    success_url = reverse_lazy("consultation_merci")

    @staticmethod
    def _lire_date(texte, fmt):
        # Une date invalide dans l'URL est simplement ignorée
        try:
            return datetime.strptime(texte, fmt).date()
        except (TypeError, ValueError):
            return None

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        aujourd_hui = timezone.localdate()
        premier_min = aujourd_hui.replace(day=1)
        premier_max = (aujourd_hui + timedelta(days=horizon_jours())).replace(day=1)

        # Mois affiché : ?mois=AAAA-MM, sinon celui du jour choisi, sinon le mois courant
        jour = self._lire_date(self.request.GET.get("jour"), "%Y-%m-%d")
        premier = self._lire_date(self.request.GET.get("mois"), "%Y-%m")
        if premier is None:
            premier = jour.replace(day=1) if jour else premier_min
        premier = min(max(premier, premier_min), premier_max)

        # L'agenda charge disponibilités, jours fermés et plages prises en une seule fois
        semaines_dates = calendar.Calendar(firstweekday=0).monthdatescalendar(premier.year, premier.month)
        agenda = Agenda(semaines_dates[0][0], semaines_dates[-1][-1])
        creneaux_par_jour = {
            d: agenda.creneaux(d)
            for semaine in semaines_dates
            for d in semaine
            if d.month == premier.month
        }
        jours_dispo = [d for d, creneaux in sorted(creneaux_par_jour.items()) if creneaux]

        # Jour sans plage libre : on sélectionne le premier jour disponible du mois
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

        # Flèches ‹ › limitées au mois courant et à l'horizon de réservation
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

        # Après une erreur de formulaire, la plage choisie reste cochée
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
            # La contrainte unique de la base empêche deux réservations sur la même plage
            with transaction.atomic():
                rdv.save()
        except IntegrityError:
            form.add_error("creneau", "Ce moment vient d'être réservé. Choisissez-en un autre.")
            return self.form_invalid(form)

        self.request.session["rendezvous_id"] = rdv.pk
        self._envoyer_courriels(rdv)
        return redirect(self.success_url)

    def _envoyer_courriels(self, rdv):
        lien_annulation = self.request.build_absolute_uri(reverse("consultation_annuler", args=[rdv.jeton]))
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
    """Confirmation de la réservation."""
    template_name = "pages/consultation_merci.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pk = self.request.session.get("rendezvous_id")
        context["rdv"] = RendezVous.objects.filter(pk=pk).first() if pk else None
        return context


class AnnulerConsultationView(TemplateView):
    """Annulation par le client, via le lien unique (jeton) reçu par courriel."""
    template_name = "pages/consultation_annuler.html"
    http_method_names = ["get", "post"]

    def dispatch(self, request, *args, **kwargs):
        self.rdv = get_object_or_404(RendezVous, jeton=kwargs["jeton"])
        return super().dispatch(request, *args, **kwargs)

    def annulable(self):
        # Seul un rendez-vous confirmé et à venir peut être annulé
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
        # Redirection après POST : évite une double annulation si la page est rechargée
        return redirect(request.path)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["rdv"] = self.rdv
        context["annulable"] = self.annulable()
        return context


# --- Diagnostic interactif ------------------------------------------------

class DiagnosticView(CreateView):
    """Diagnostic en 5 questions : enregistre les réponses et calcule une recommandation."""
    model = Diagnostic
    form_class = DiagnosticForm
    template_name = "pages/diagnostic.html"

    def get_initial(self):
        # ?type=PME ou ?type=OBNL (depuis l'accueil) préremplit la question 1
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
        # Les règles de recommandation sont dans diagnostic.py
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
    """Résultat du diagnostic, retrouvé par son jeton (UUID impossible à deviner)."""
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


# --- Demande de soumission ------------------------------------------------

class SoumissionView(CreateView):
    """Demande de soumission avec pièce jointe facultative (stockée dans un dossier privé)."""
    model = DemandeSoumission
    form_class = DemandeSoumissionForm
    template_name = "pages/soumission.html"
    success_url = reverse_lazy("soumission_merci")

    def get_initial(self):
        # Préremplissage depuis une fiche de service : ?service=slug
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
            # Le fichier est renommé sur le disque : on garde le nom d'origine pour l'admin
            demande.nom_fichier = fichier.name[:255]
        # La demande et sa première ligne d'historique sont enregistrées ensemble
        with transaction.atomic():
            demande.save()
            HistoriqueSoumission.objects.create(soumission=demande, statut=demande.statut)

        self.request.session["soumission_id"] = demande.pk
        self._envoyer_courriels(demande)
        return redirect(self.success_url)

    def _envoyer_courriels(self, demande):
        service = demande.service.nom if demande.service else "Non précisé"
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
                f"{demande.organisation} ({demande.type_organisation}, {demande.nb_personnes} personnes)\n\n"
                f"Service : {service}\n"
                f"Intervention : {demande.get_intervention_display()}\n"
                f"Échéancier : {demande.echeancier or 'non précisé'}\n"
                f"Budget : {demande.get_budget_display() or 'non précisé'}\n"
                f"Pièce jointe : {demande.nom_fichier or 'aucune'}\n\n"
                f"{demande.description}"
            ),
            [courriel_equipe()],
            demande.numero,
        )


class SoumissionMerciView(TemplateView):
    """Confirmation de la demande de soumission."""
    template_name = "pages/soumission_merci.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pk = self.request.session.get("soumission_id")
        context["demande"] = (
            DemandeSoumission.objects.select_related("service").filter(pk=pk).first() if pk else None
        )
        return context


# --- Pages légales --------------------------------------------------------

class PageView(DetailView):
    """Page de contenu modifiable dans l'admin (politique de confidentialité, témoins, etc.)."""
    template_name = "pages/page.html"
    context_object_name = "page"

    def get_queryset(self):
        return Page.objects.filter(publie=True)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["blocs"] = self.object.blocs()
        return context