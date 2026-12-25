import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Count, Prefetch, Q
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.generic import CreateView, DetailView, ListView, TemplateView
import calendar
from datetime import datetime, timedelta
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.urls import reverse
from .dates_fr import date_fr, heure_fr, mois_fr
from .forms import RendezVousForm
from .models import RendezVous
from .reservations import FUSEAU, HORIZON_JOURS, Agenda

from .forms import DemandeContactForm
from .models import (
    CategorieRessource, CategorieService, Clientele, DemandeContact,
    Forfait, Problematique, Ressource, Service, TypeForfait,
)

logger = logging.getLogger(__name__)

class AccueilView(TemplateView):
    template_name = "pages/accueil.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["categories"] = CategorieService.objects.filter(actif=True)
        context["types_forfaits"] = TypeForfait.objects.all()
        return context


class ServicesView(ListView):
    """Catalogue : catégories et leurs services, avec filtre PME / OBNL et recherche."""
    template_name = "pages/services.html"
    context_object_name = "categories"

    def get_services(self):
        services = Service.objects.filter(actif=True)
        clientele = self.request.GET.get("clientele")
        if clientele in (Clientele.PME, Clientele.OBNL):
            # Un service « PME et OBNL » apparaît dans les deux filtres
            services = services.filter(clientele__in=[clientele, Clientele.COMMUNE])
        q = self.request.GET.get("q", "").strip()
        if q:
            services = services.filter(
                Q(nom__icontains=q) | Q(description__icontains=q) | Q(problematique__icontains=q)
            )
        return services

    def get_queryset(self):
        services = self.get_services()
        return (
            CategorieService.objects.filter(actif=True, services__in=services)
            .distinct()
            .prefetch_related(Prefetch("services", queryset=services, to_attr="services_filtres"))
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["clientele"] = self.request.GET.get("clientele", "")
        context["q"] = self.request.GET.get("q", "")
        return context


class ServiceDetailView(DetailView):
    """Fiche détaillée d'un service."""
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
    """Forfaits par type (onglets) avec tableau comparatif."""
    template_name = "pages/forfaits.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        types = list(
            TypeForfait.objects.prefetch_related(
                Prefetch("forfaits", queryset=Forfait.objects.filter(actif=True), to_attr="forfaits_actifs")
            )
        )

        # Type sélectionné : ?type=slug, sinon le type mis en avant, sinon le premier
        slug = self.request.GET.get("type")
        selection = next((t for t in types if t.slug == slug), None)
        if selection is None:
            selection = next((t for t in types if t.mis_en_avant), types[0] if types else None)

        forfaits = selection.forfaits_actifs if selection else []

        # Tableau comparatif : chaque prestation, cochée pour les forfaits qui l'incluent
        prestations = []
        for f in forfaits:
            for p in f.liste_prestations():
                if p not in prestations:
                    prestations.append(p)
        comparaison = [(p, [p in f.liste_prestations() for f in forfaits]) for p in prestations]

        context.update({
            "types": types,
            "selection": selection,
            "forfaits": forfaits,
            "comparaison": comparaison,
            "autres_types": [t for t in types if t != selection],
        })
        return context
    
class MissionsView(TemplateView):
    """Espaces PME et OBNL : problématiques et services proposés."""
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
        self.categorie_active = self.request.GET.get("categorie", "")
        self.q = self.request.GET.get("q", "").strip()
        self.filtre = bool(self.categorie_active or self.q)

        qs = base
        self.a_la_une = None
        if not self.filtre:
            self.a_la_une = base.first()
            if self.a_la_une:
                qs = qs.exclude(pk=self.a_la_une.pk)

        if self.categorie_active:
            qs = qs.filter(categorie__slug=self.categorie_active)
        if self.q:
            qs = qs.filter(
                Q(titre__icontains=self.q)
                | Q(resume__icontains=self.q)
                | Q(contenu__icontains=self.q)
            )
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["a_la_une"] = self.a_la_une if ctx["page_obj"].number == 1 else None
        ctx["q"] = self.q
        ctx["filtre"] = self.filtre
        ctx["categorie_active"] = self.categorie_active
        ctx["categories"] = (
            CategorieRessource.objects
            .annotate(nb=Count("ressources", filter=Q(ressources__publie=True)))
            .filter(nb__gt=0)
        )
        params = self.request.GET.copy()
        params.pop("page", None)
        ctx["params_pagination"] = params.urlencode()
        return ctx


class RessourceDetailView(DetailView):
    template_name = "pages/ressource_detail.html"
    context_object_name = "ressource"

    def get_queryset(self):
        return Ressource.objects.filter(publie=True).select_related("categorie")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        r = self.object
        ctx["blocs"] = r.blocs()
        ctx["service_lie"] = r.services.filter(actif=True).first()
        ctx["a_lire_aussi"] = (
            Ressource.objects.filter(publie=True, categorie=r.categorie)
            .exclude(pk=r.pk)[:3]
        )
        return ctx
    
    
class ContactView(CreateView):
    model = DemandeContact
    form_class = DemandeContactForm
    template_name = "pages/contact.html"
    success_url = reverse_lazy("contact_merci")

    def form_valid(self, form):
        # Un robot a rempli le champ caché : on fait semblant que tout va bien.
        if form.est_spam():
            return redirect(self.success_url)

        demande = form.save(commit=False)
        demande.consentement_le = timezone.now()
        demande.save()
        self.request.session["demande_contact_id"] = demande.pk

        try:
            # Accusé de réception au client
            send_mail(
                subject=f"Nous avons bien reçu votre message ({demande.numero})",
                message=(
                    f"Bonjour {demande.nom},\n\n"
                    f"Merci d'avoir écrit à Partenaire RH et opérations. "
                    f"Nous avons bien reçu votre message « {demande.objet} » "
                    f"et nous vous répondrons rapidement.\n\n"
                    f"Numéro de votre demande : {demande.numero}\n\n"
                    f"Partenaire RH et opérations"
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[demande.courriel],
            )
            # Notification à l'équipe
            send_mail(
                subject=f"Nouveau message : {demande.organisation} ({demande.numero})",
                message=(
                    f"{demande.nom} · {demande.courriel} · {demande.telephone or 'pas de téléphone'}\n"
                    f"{demande.organisation} ({demande.type_organisation})\n\n"
                    f"Objet : {demande.objet}\n\n{demande.description}"
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[settings.COURRIEL_EQUIPE],
            )
        except Exception:
            logger.exception("Échec de l'envoi des courriels pour %s", demande.numero)

        return redirect(self.success_url)


class ContactMerciView(TemplateView):
    template_name = "pages/contact_merci.html"

    def get(self, request, *args, **kwargs):
        pk = request.session.get("demande_contact_id")
        self.demande = DemandeContact.objects.filter(pk=pk).first() if pk else None
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["demande"] = self.demande
        return ctx
    
class ConsultationView(CreateView):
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
        ctx = super().get_context_data(**kwargs)
        aujourd_hui = timezone.localdate()
        premier_min = aujourd_hui.replace(day=1)
        premier_max = (aujourd_hui + timedelta(days=HORIZON_JOURS)).replace(day=1)

        jour = self._lire_date(self.request.GET.get("jour"), "%Y-%m-%d")
        premier = self._lire_date(self.request.GET.get("mois"), "%Y-%m")
        if premier is None:
            premier = jour.replace(day=1) if jour else premier_min
        premier = min(max(premier, premier_min), premier_max)

        semaines_dates = calendar.Calendar(firstweekday=0).monthdatescalendar(premier.year, premier.month)
        agenda = Agenda(semaines_dates[0][0], semaines_dates[-1][-1])
        creneaux_par_jour = {
            d: agenda.creneaux(d)
            for semaine in semaines_dates for d in semaine if d.month == premier.month
        }
        jours_dispo = [d for d, c in sorted(creneaux_par_jour.items()) if c]

        if jour not in jours_dispo:
            jour = jours_dispo[0] if jours_dispo else None

        mois_txt = premier.strftime("%Y-%m")
        ctx["semaines"] = [
            [{
                "dans_mois": d.month == premier.month,
                "numero": d.day,
                "dispo": d in jours_dispo,
                "selection": d == jour,
                "url": f"?mois={mois_txt}&jour={d:%Y-%m-%d}#moment",
            } for d in semaine]
            for semaine in semaines_dates
        ]
        ctx["mois_libelle"] = mois_fr(premier.year, premier.month)

        precedent = (premier - timedelta(days=1)).replace(day=1)
        suivant = (premier + timedelta(days=32)).replace(day=1)
        ctx["mois_precedent"] = f"?mois={precedent:%Y-%m}" if precedent >= premier_min else ""
        ctx["mois_suivant"] = f"?mois={suivant:%Y-%m}" if suivant <= premier_max else ""

        ctx["jour"] = jour
        ctx["jour_libelle"] = date_fr(jour).capitalize() if jour else ""
        ctx["creneaux"] = [
            {"valeur": t.isoformat(), "heure": heure_fr(t),
             "libelle": f"{date_fr(t.date(), avec_jour=False)} à {heure_fr(t)}"}
            for t in creneaux_par_jour.get(jour, [])
        ]

        choisi = self.request.POST.get("creneau", "")
        ctx["creneau_choisi"] = choisi
        ctx["libelle_choisi"] = next((c["libelle"] for c in ctx["creneaux"] if c["valeur"] == choisi), "")
        return ctx

    def form_valid(self, form):
        if form.est_spam():
            return redirect(self.success_url)

        rdv = form.save(commit=False)
        rdv.debut = form.cleaned_data["creneau"]
        rdv.consentement_le = timezone.now()
        try:
            with transaction.atomic():
                rdv.save()
        except IntegrityError:
            form.add_error("creneau", "Ce moment vient d'être réservé. Choisissez-en un autre.")
            return self.form_invalid(form)

        self.request.session["rendezvous_id"] = rdv.pk
        self._envoyer_courriels(rdv)
        return redirect(self.success_url)

    def _envoyer_courriels(self, rdv):
        lien_annulation = self.request.build_absolute_uri(
            reverse("consultation_annuler", args=[rdv.jeton])
        )
        if rdv.mode == RendezVous.Mode.VISIO:
            precision = "Le lien de visioconférence vous sera envoyé avant la rencontre."
        else:
            precision = f"Nous vous appellerons au {rdv.telephone}."
        try:
            send_mail(
                subject=f"Consultation confirmée : {rdv.quand}",
                message=(
                    f"Bonjour {rdv.nom},\n\n"
                    f"Votre consultation gratuite de 30 minutes est confirmée.\n\n"
                    f"Quand : {rdv.quand} (heure de l'Est)\n"
                    f"Mode : {rdv.get_mode_display()}\n"
                    f"Numéro : {rdv.numero}\n\n"
                    f"{precision}\n\n"
                    f"Besoin de modifier ou d'annuler ? {lien_annulation}\n\n"
                    f"Au plaisir de vous parler,\nPartenaire RH et opérations"
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[rdv.courriel],
            )
            send_mail(
                subject=f"Nouvelle consultation : {rdv.organisation} · {rdv.quand}",
                message=(
                    f"{rdv.nom} · {rdv.courriel} · {rdv.telephone or 'pas de téléphone'}\n"
                    f"{rdv.organisation} ({rdv.type_organisation})\n"
                    f"{rdv.quand} · {rdv.get_mode_display()}\n\n"
                    f"Besoin : {rdv.besoin or '(non précisé)'}"
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[settings.COURRIEL_EQUIPE],
            )
        except Exception:
            logger.exception("Échec de l'envoi des courriels pour %s", rdv.numero)


class ConsultationMerciView(TemplateView):
    template_name = "pages/consultation_merci.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        pk = self.request.session.get("rendezvous_id")
        ctx["rdv"] = RendezVous.objects.filter(pk=pk).first() if pk else None
        return ctx


class AnnulerConsultationView(TemplateView):
    template_name = "pages/consultation_annuler.html"

    def dispatch(self, request, *args, **kwargs):
        self.rdv = get_object_or_404(RendezVous, jeton=kwargs["jeton"])
        return super().dispatch(request, *args, **kwargs)

    def annulable(self):
        return self.rdv.statut == RendezVous.Statut.CONFIRME and self.rdv.debut > timezone.now()

    def post(self, request, *args, **kwargs):
        if self.annulable():
            self.rdv.statut = RendezVous.Statut.ANNULE
            self.rdv.save(update_fields=["statut"])
            try:
                send_mail(
                    subject=f"Consultation annulée : {self.rdv.organisation} · {self.rdv.quand}",
                    message=f"{self.rdv.nom} ({self.rdv.courriel}) a annulé sa consultation du {self.rdv.quand}.",
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[settings.COURRIEL_EQUIPE],
                )
            except Exception:
                logger.exception("Échec du courriel d'annulation pour %s", self.rdv.numero)
        return redirect(request.path)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["rdv"] = self.rdv
        ctx["annulable"] = self.annulable()
        return ctx