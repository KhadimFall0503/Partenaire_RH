import csv
from datetime import timedelta

from django import forms
from django.conf import settings
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html

from .models import (
    AbonneInfolettre,
    Achat,
    CategorieRessource,
    CategorieService,
    DemandeContact,
    DemandeSoumission,
    Diagnostic,
    Disponibilite,
    DisponibiliteDate,
    Forfait,
    HistoriqueSoumission,
    JourFerme,
    Page,
    Parametres,
    Problematique,
    RendezVous,
    Ressource,
    Service,
    TypeForfait,
)

admin.site.site_header = "Partenaire RH et opérations"
admin.site.site_title = "Administration"
admin.site.index_title = "Tableau de bord"


# =============================================================================
# Outils communs
# =============================================================================

def pastille(obj):
    """Statut affiché en pastille de couleur (styles dans admin_rh.css)."""
    return format_html('<span class="rh-badge rh-badge--{}">{}</span>', obj.statut, obj.get_statut_display())


def onglets_statut(request, modele):
    """Onglets « Toutes (n) », « Nouvelle (n) »… au-dessus de la liste."""
    statut_actif = request.GET.get("statut__exact", "")
    onglets = [{"libelle": "Toutes", "nb": modele.objects.count(), "url": "?", "actif": not statut_actif}]
    for valeur, libelle in modele.Statut.choices:
        onglets.append({
            "libelle": libelle,
            "nb": modele.objects.filter(statut=valeur).count(),
            "url": f"?statut__exact={valeur}",
            "actif": statut_actif == valeur,
        })
    return onglets


CARACTERES_FORMULE = ("=", "+", "-", "@", "\t", "\r")


def cellule_sure(valeur):
    """Empêche Excel d'exécuter une formule saisie par un visiteur (ex. « =HYPERLINK(...) »)."""
    if valeur is None:
        return ""
    if isinstance(valeur, str) and valeur.startswith(CARACTERES_FORMULE):
        return "'" + valeur
    return valeur


def reponse_csv(nom_fichier, entetes, lignes):
    """Fichier CSV lisible par Excel (séparateur « ; » et accents conservés)."""
    reponse = HttpResponse(content_type="text/csv; charset=utf-8")
    reponse["Content-Disposition"] = f'attachment; filename="{nom_fichier}"'
    reponse["Cache-Control"] = "private, no-store"
    reponse.write("\ufeff")
    writer = csv.writer(reponse, delimiter=";")
    writer.writerow(entetes)
    writer.writerows([cellule_sure(valeur) for valeur in ligne] for ligne in lignes)
    return reponse


def date_locale(valeur, fmt="%Y-%m-%d %H:%M"):
    return timezone.localtime(valeur).strftime(fmt) if valeur else ""


def apercu_image(fichier, hauteur=120):
    if not fichier:
        return "Aucune image"
    return format_html(
        '<img src="{}" alt="" style="height:{}px;border-radius:8px;object-fit:cover">', fichier.url, hauteur
    )


# =============================================================================
# Catalogue
# =============================================================================

class ServiceInline(admin.TabularInline):
    model = Service
    fields = ("nom", "clientele", "ordre", "actif")
    extra = 0
    show_change_link = True


@admin.register(CategorieService)
class CategorieServiceAdmin(admin.ModelAdmin):
    list_display = ("nom", "description_courte", "ordre", "actif")
    list_editable = ("ordre", "actif")
    prepopulated_fields = {"slug": ("nom",)}
    inlines = [ServiceInline]


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("nom", "categorie", "clientele", "a_une_image", "ordre", "actif")
    list_editable = ("ordre", "actif")
    list_filter = ("categorie", "clientele", "actif")
    search_fields = ("nom", "description", "prestations")
    prepopulated_fields = {"slug": ("nom",)}
    readonly_fields = ("apercu",)
    fieldsets = (
        (None, {"fields": ("categorie", "nom", "slug", "clientele", "ordre", "actif")}),
        ("Image", {"fields": ("image", "apercu", "texte_image")}),
        ("Présentation", {"fields": ("problematique", "description")}),
        ("Détails", {"fields": ("prestations", "livrables", "modalite", "duree_indicative")}),
    )

    @admin.display(description="Image", boolean=True)
    def a_une_image(self, obj):
        return bool(obj.image)

    @admin.display(description="Aperçu")
    def apercu(self, obj):
        return apercu_image(obj.image)


@admin.register(TypeForfait)
class TypeForfaitAdmin(admin.ModelAdmin):
    list_display = ("nom", "mis_en_avant", "ordre")
    list_editable = ("mis_en_avant", "ordre")
    prepopulated_fields = {"slug": ("nom",)}


@admin.register(Forfait)
class ForfaitAdmin(admin.ModelAdmin):
    list_display = ("nom", "type", "afficher_prix", "heures_par_mois", "ordre", "actif")
    list_editable = ("ordre", "actif")
    list_filter = ("type", "actif")
    search_fields = ("nom", "description", "prestations")
    prepopulated_fields = {"slug": ("nom",)}
    filter_horizontal = ("services",)


@admin.register(Problematique)
class ProblematiqueAdmin(admin.ModelAdmin):
    list_display = ("libelle", "clientele", "ordre", "actif")
    list_editable = ("ordre", "actif")
    list_filter = ("clientele", "actif")
    search_fields = ("libelle", "description")
    filter_horizontal = ("services",)


# =============================================================================
# Contenu
# =============================================================================

@admin.register(CategorieRessource)
class CategorieRessourceAdmin(admin.ModelAdmin):
    list_display = ("nom", "ordre")
    list_editable = ("ordre",)
    prepopulated_fields = {"slug": ("nom",)}


@admin.register(Ressource)
class RessourceAdmin(admin.ModelAdmin):
    list_display = ("titre", "type", "categorie", "prix_affiche", "nb_ventes", "date_publication", "publie")
    list_filter = ("type", "categorie", "clientele", "est_payante", "publie")
    list_editable = ("publie",)
    search_fields = ("titre", "resume", "contenu")
    prepopulated_fields = {"slug": ("titre",)}
    filter_horizontal = ("services",)
    date_hierarchy = "date_publication"
    readonly_fields = ("lien_fichier_vendu",)
    fieldsets = (
        (None, {"fields": ("titre", "slug", "type", "categorie", "clientele")}),
        ("Contenu", {"fields": ("resume", "image", "contenu", "fichier", "nb_pages")}),
        ("Vente", {
            "fields": ("est_payante", "prix", "fichier_vendu", "lien_fichier_vendu"),
            "description": "Une ressource payante n'a pas de fichier gratuit : "
                           "le fichier vendu est envoyé par un lien personnel après paiement.",
        }),
        ("Publication", {"fields": ("services", "date_publication", "publie")}),
    )

    @admin.display(description="Prix", ordering="prix")
    def prix_affiche(self, obj):
        return obj.afficher_prix()

    @admin.display(description="Ventes")
    def nb_ventes(self, obj):
        return obj.achats.filter(statut=Achat.Statut.PAYE).count() if obj.est_payante else "—"

    @admin.display(description="Fichier vendu actuel")
    def lien_fichier_vendu(self, obj):
        if not obj.pk or not obj.fichier_vendu:
            return "Aucun"
        url = reverse("admin:pages_ressource_fichier_vendu", args=[obj.pk])
        return format_html('<a href="{}">Télécharger pour vérifier</a>', url)

    def get_urls(self):
        urls = [
            path("<int:pk>/fichier-vendu/", self.admin_site.admin_view(self.telecharger_fichier_vendu),
                 name="pages_ressource_fichier_vendu"),
        ]
        return urls + super().get_urls()

    def telecharger_fichier_vendu(self, request, pk):
        ressource = get_object_or_404(Ressource, pk=pk)
        if not self.has_view_permission(request, ressource) or not ressource.fichier_vendu:
            raise Http404
        return FileResponse(ressource.fichier_vendu.open("rb"), as_attachment=True,
                            filename=ressource.fichier_vendu.name.rsplit("/", 1)[-1])


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ("titre", "slug", "publie", "mis_a_jour", "voir")
    list_editable = ("publie",)
    prepopulated_fields = {"slug": ("titre",)}
    search_fields = ("titre", "contenu")

    @admin.display(description="Sur le site")
    def voir(self, obj):
        return format_html('<a href="{}" target="_blank" rel="noopener">Voir ↗</a>', obj.get_absolute_url())


# =============================================================================
# Ventes
# =============================================================================

@admin.register(Achat)
class AchatAdmin(admin.ModelAdmin):
    change_list_template = "admin/rh_change_list_onglets.html"
    list_display = ("numero", "ressource", "courriel", "montant_affiche", "statut_badge", "paye_le", "telechargements")
    list_display_links = ("numero", "ressource")
    list_filter = ("statut", "ressource", "paye_le")
    search_fields = ("courriel", "nom", "ressource__titre", "stripe_session", "stripe_paiement")
    list_select_related = ("ressource",)
    date_hierarchy = "cree_le"
    actions = ["exporter_csv", "prolonger_lien"]
    readonly_fields = (
        "ressource", "nom", "courriel", "montant", "montant_total", "devise", "statut",
        "stripe_session", "lien_stripe", "telechargements", "expire_le", "cree_le", "paye_le",
    )
    fieldsets = (
        ("Achat", {"fields": ("ressource", "statut", "montant", "montant_total", "devise")}),
        ("Client", {"fields": ("nom", "courriel")}),
        ("Téléchargement", {"fields": ("telechargements", "expire_le")}),
        ("Stripe", {"fields": ("lien_stripe", "stripe_session"), "classes": ("collapse",)}),
        ("Dates", {"fields": ("cree_le", "paye_le")}),
    )

    # Les achats sont créés et confirmés par Stripe uniquement
    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="Montant", ordering="montant_total")
    def montant_affiche(self, obj):
        return obj.afficher_montant()

    @admin.display(description="Statut", ordering="statut")
    def statut_badge(self, obj):
        return pastille(obj)

    @admin.display(description="Paiement dans Stripe")
    def lien_stripe(self, obj):
        if not obj.stripe_paiement:
            return "—"
        mode = "test/" if settings.STRIPE_SECRET_KEY.startswith("sk_test_") else ""
        url = f"https://dashboard.stripe.com/{mode}payments/{obj.stripe_paiement}"
        return format_html('<a href="{}" target="_blank" rel="noopener">Ouvrir dans Stripe ↗</a>', url)

    def changelist_view(self, request, extra_context=None):
        extra_context = {
            **(extra_context or {}),
            "onglets": onglets_statut(request, Achat),
            "title": "Achats",
            "export_url": reverse("admin:pages_achat_export"),
        }
        return super().changelist_view(request, extra_context=extra_context)

    def get_urls(self):
        urls = [
            path("export/", self.admin_site.admin_view(self.exporter_tout), name="pages_achat_export"),
        ]
        return urls + super().get_urls()

    def exporter_tout(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        queryset = Achat.objects.select_related("ressource")
        statut = request.GET.get("statut__exact")
        if statut:
            queryset = queryset.filter(statut=statut)
        return self._csv(queryset)

    @admin.action(description="Exporter la sélection (CSV)")
    def exporter_csv(self, request, queryset):
        return self._csv(queryset.select_related("ressource"))

    def _csv(self, queryset):
        return reponse_csv(
            "achats.csv",
            ["Numéro", "Payé le", "Ressource", "Nom", "Courriel", "Avant taxes", "Total payé", "Statut"],
            (
                [
                    a.numero,
                    date_locale(a.paye_le),
                    a.ressource.titre, a.nom, a.courriel,
                    f"{a.montant:.2f}".replace(".", ","),
                    f"{a.montant_total:.2f}".replace(".", ",") if a.montant_total is not None else "",
                    a.get_statut_display(),
                ]
                for a in queryset
            ),
        )

    @admin.action(description="Prolonger le lien de 7 jours et remettre les téléchargements à zéro")
    def prolonger_lien(self, request, queryset):
        nb = queryset.filter(statut=Achat.Statut.PAYE).update(
            expire_le=timezone.now() + timedelta(days=7), telechargements=0
        )
        self.message_user(request, f"{nb} lien(s) prolongé(s). Le client peut réutiliser le lien reçu par courriel.")


# =============================================================================
# Demandes de contact
# =============================================================================

@admin.register(DemandeContact)
class DemandeContactAdmin(admin.ModelAdmin):
    change_list_template = "admin/rh_change_list_onglets.html"
    list_display = ("numero", "nom", "type_organisation", "courriel", "statut_badge", "cree_le")
    list_display_links = ("numero", "nom")
    list_filter = ("type_organisation", "cree_le")
    search_fields = ("nom", "organisation", "courriel", "description")
    readonly_fields = ("cree_le", "consentement_le")
    actions = ["exporter_csv", "marquer_lue", "marquer_repondue"]
    fieldsets = (
        ("Demandeur", {"fields": ("nom", "courriel", "type_organisation")}),
        ("Message", {"fields": ("description",)}),
        ("Informations complémentaires", {
            "fields": ("organisation", "telephone", "secteur", "taille", "moyen_communication", "objet"),
            "classes": ("collapse",),
        }),
        ("Suivi", {"fields": ("statut", "note_interne", "cree_le", "consentement_le")}),
    )

    def has_add_permission(self, request):
        return False

    @admin.display(description="Statut", ordering="statut")
    def statut_badge(self, obj):
        return pastille(obj)

    def changelist_view(self, request, extra_context=None):
        extra_context = {
            **(extra_context or {}),
            "onglets": onglets_statut(request, DemandeContact),
            "title": "Demandes de contact",
            "export_url": reverse("admin:pages_demandecontact_export"),
        }
        return super().changelist_view(request, extra_context=extra_context)

    def get_urls(self):
        urls = [
            path("export/", self.admin_site.admin_view(self.exporter_tout), name="pages_demandecontact_export"),
        ]
        return urls + super().get_urls()

    def exporter_tout(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        queryset = DemandeContact.objects.all()
        statut = request.GET.get("statut__exact")
        if statut:
            queryset = queryset.filter(statut=statut)
        return self._csv(queryset)

    @admin.action(description="Exporter la sélection (CSV)")
    def exporter_csv(self, request, queryset):
        return self._csv(queryset)

    def _csv(self, queryset):
        return reponse_csv(
            "demandes_contact.csv",
            ["Numéro", "Reçue le", "Nom", "Courriel", "Type", "Message", "Statut"],
            (
                [d.numero, date_locale(d.cree_le), d.nom, d.courriel,
                 d.type_organisation, d.description, d.get_statut_display()]
                for d in queryset
            ),
        )

    @admin.action(description="Marquer comme lue")
    def marquer_lue(self, request, queryset):
        queryset.update(statut=DemandeContact.Statut.LUE)

    @admin.action(description="Marquer comme répondue")
    def marquer_repondue(self, request, queryset):
        queryset.update(statut=DemandeContact.Statut.REPONDUE)


# =============================================================================
# Consultation gratuite : disponibilités et rendez-vous
# =============================================================================

@admin.register(Disponibilite)
class DisponibiliteAdmin(admin.ModelAdmin):
    list_display = ("jour_semaine", "heure_debut", "heure_fin", "actif")
    list_editable = ("heure_debut", "heure_fin", "actif")
    list_filter = ("jour_semaine", "actif")


@admin.register(DisponibiliteDate)
class DisponibiliteDateAdmin(admin.ModelAdmin):
    list_display = ("date", "heure_debut", "heure_fin", "actif")
    list_editable = ("heure_debut", "heure_fin", "actif")
    list_filter = ("actif",)
    date_hierarchy = "date"


@admin.register(JourFerme)
class JourFermeAdmin(admin.ModelAdmin):
    list_display = ("date", "motif")
    date_hierarchy = "date"


class RendezVousAdminForm(forms.ModelForm):
    class Meta:
        model = RendezVous
        fields = "__all__"

    def clean(self):
        donnees = super().clean()
        debut = donnees.get("debut")
        if debut and donnees.get("statut") == RendezVous.Statut.CONFIRME:
            pris = RendezVous.objects.filter(plage_reservee=debut).exclude(pk=self.instance.pk)
            if pris.exists():
                raise forms.ValidationError({"debut": "Un rendez-vous confirmé existe déjà à cette date et heure."})
        return donnees


@admin.register(RendezVous)
class RendezVousAdmin(admin.ModelAdmin):
    form = RendezVousAdminForm
    list_display = ("numero", "quand_affiche", "organisation", "type_organisation", "mode", "statut_badge")
    list_display_links = ("numero", "organisation")
    list_filter = ("statut", "mode", "type_organisation", "debut")
    search_fields = ("nom", "organisation", "courriel", "besoin")
    date_hierarchy = "debut"
    readonly_fields = ("jeton", "cree_le", "consentement_le")
    actions = ["marquer_termine", "marquer_annule"]
    fieldsets = (
        ("Rendez-vous", {"fields": ("debut", "mode", "lien_visio", "statut")}),
        ("Client", {"fields": ("nom", "organisation", "type_organisation", "courriel", "telephone")}),
        ("Besoin", {"fields": ("besoin", "note_interne")}),
        ("Traçabilité", {"fields": ("cree_le", "consentement_le", "jeton"), "classes": ("collapse",)}),
    )

    @admin.display(description="Quand", ordering="debut")
    def quand_affiche(self, obj):
        return obj.quand

    @admin.display(description="Statut", ordering="statut")
    def statut_badge(self, obj):
        return pastille(obj)

    # update() contourne save() : on libère la plage explicitement
    @admin.action(description="Marquer comme terminé")
    def marquer_termine(self, request, queryset):
        queryset.update(statut=RendezVous.Statut.TERMINE, plage_reservee=None)

    @admin.action(description="Marquer comme annulé")
    def marquer_annule(self, request, queryset):
        queryset.update(statut=RendezVous.Statut.ANNULE, plage_reservee=None)


# =============================================================================
# Diagnostic (non lié sur le site pour l'instant, données conservées)
# =============================================================================

@admin.register(Diagnostic)
class DiagnosticAdmin(admin.ModelAdmin):
    list_display = ("cree_le", "type_organisation", "besoin", "taille", "intervention", "echeance", "statut_badge")
    list_filter = ("statut", "type_organisation", "besoin", "intervention", "echeance", "cree_le")
    date_hierarchy = "cree_le"
    readonly_fields = (
        "type_organisation", "besoin", "taille", "intervention", "echeance",
        "services", "type_forfait", "cree_le",
    )
    fields = (
        "statut", "type_organisation", "taille", "besoin", "intervention", "echeance",
        "services", "type_forfait", "cree_le",
    )
    actions = ["marquer_lu"]

    def has_add_permission(self, request):
        return False

    @admin.display(description="Statut", ordering="statut")
    def statut_badge(self, obj):
        return pastille(obj)

    @admin.action(description="Marquer comme lu")
    def marquer_lu(self, request, queryset):
        queryset.update(statut=Diagnostic.Statut.LU)


# =============================================================================
# Demandes de soumission
# =============================================================================

class HistoriqueSoumissionInline(admin.TabularInline):
    model = HistoriqueSoumission
    extra = 0
    can_delete = False
    fields = ("statut", "par", "le")
    readonly_fields = ("statut", "par", "le")
    verbose_name_plural = "Historique"

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(DemandeSoumission)
class DemandeSoumissionAdmin(admin.ModelAdmin):
    change_list_template = "admin/rh_change_list_onglets.html"
    list_display = ("numero", "organisation", "type_organisation", "service", "urgence", "statut_badge", "cree_le")
    list_display_links = ("numero", "organisation")
    list_filter = ("type_organisation", "intervention", "urgence", "secteur", "provenance", "cree_le")
    search_fields = ("nom", "organisation", "courriel", "description")
    list_select_related = ("service",)
    filter_horizontal = ("autres_services",)
    inlines = [HistoriqueSoumissionInline]
    actions = ["exporter_csv", "passer_en_analyse", "marquer_proposition_envoyee"]
    readonly_fields = ("cree_le", "consentement_le", "piece_jointe")
    fieldsets = (
        ("Demandeur", {"fields": (
            "nom", "organisation", "courriel", "telephone", "type_organisation",
            "nb_personnes", "secteur", "provenance",
        )}),
        ("Mandat", {"fields": (
            "service", "autres_services", "intervention", "urgence", "echeancier",
            "budget", "description", "piece_jointe",
        )}),
        ("Suivi", {"fields": ("statut", "note_interne", "cree_le", "consentement_le")}),
    )

    def has_add_permission(self, request):
        return False

    @admin.display(description="Statut", ordering="statut")
    def statut_badge(self, obj):
        return pastille(obj)

    @admin.display(description="Pièce jointe")
    def piece_jointe(self, obj):
        if not obj.fichier:
            return "Aucune"
        url = reverse("admin:pages_demandesoumission_fichier", args=[obj.pk])
        return format_html('<a href="{}">{}</a>', url, obj.nom_fichier or "Télécharger")

    def get_urls(self):
        urls = [
            path("<int:pk>/fichier/", self.admin_site.admin_view(self.telecharger_fichier),
                 name="pages_demandesoumission_fichier"),
            path("export/", self.admin_site.admin_view(self.exporter_tout),
                 name="pages_demandesoumission_export"),
        ]
        return urls + super().get_urls()

    def telecharger_fichier(self, request, pk):
        demande = get_object_or_404(DemandeSoumission, pk=pk)
        if not self.has_view_permission(request, demande) or not demande.fichier:
            raise Http404
        nom = demande.nom_fichier or demande.fichier.name.rsplit("/", 1)[-1]
        return FileResponse(demande.fichier.open("rb"), as_attachment=True, filename=nom)

    def changelist_view(self, request, extra_context=None):
        extra_context = {
            **(extra_context or {}),
            "onglets": onglets_statut(request, DemandeSoumission),
            "title": "Demandes de soumission",
            "export_url": reverse("admin:pages_demandesoumission_export"),
        }
        return super().changelist_view(request, extra_context=extra_context)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change and "statut" in form.changed_data:
            HistoriqueSoumission.objects.create(soumission=obj, statut=obj.statut, par=request.user)

    def _changer_statut(self, request, queryset, statut):
        for demande in queryset.exclude(statut=statut):
            demande.statut = statut
            demande.save(update_fields=["statut"])
            HistoriqueSoumission.objects.create(soumission=demande, statut=statut, par=request.user)

    @admin.action(description="Passer en analyse")
    def passer_en_analyse(self, request, queryset):
        self._changer_statut(request, queryset, DemandeSoumission.Statut.ANALYSE)

    @admin.action(description="Marquer « Proposition envoyée »")
    def marquer_proposition_envoyee(self, request, queryset):
        self._changer_statut(request, queryset, DemandeSoumission.Statut.PROPOSITION)

    def exporter_tout(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        queryset = DemandeSoumission.objects.select_related("service").prefetch_related("autres_services")
        statut = request.GET.get("statut__exact")
        if statut:
            queryset = queryset.filter(statut=statut)
        return self._csv(queryset)

    @admin.action(description="Exporter la sélection (CSV)")
    def exporter_csv(self, request, queryset):
        return self._csv(queryset.select_related("service").prefetch_related("autres_services"))

    def _csv(self, queryset):
        return reponse_csv(
            "demandes_soumission.csv",
            ["Numéro", "Reçue le", "Nom", "Organisation", "Courriel", "Téléphone", "Type", "Personnes",
             "Secteur", "Service", "Autres services", "Intervention", "Urgence", "Échéancier", "Budget",
             "Provenance", "Statut"],
            (
                [
                    d.numero, date_locale(d.cree_le), d.nom, d.organisation, d.courriel,
                    d.telephone, d.type_organisation, d.nb_personnes, d.get_secteur_display(),
                    d.service.nom if d.service else "",
                    ", ".join(s.nom for s in d.autres_services.all()),
                    d.get_intervention_display(), d.get_urgence_display(), d.echeancier,
                    d.get_budget_display(), d.get_provenance_display(), d.get_statut_display(),
                ]
                for d in queryset
            ),
        )


# =============================================================================
# Paramètres du site et infolettre
# =============================================================================

@admin.register(Parametres)
class ParametresAdmin(admin.ModelAdmin):
    fieldsets = (
        ("Entreprise", {"fields": ("nom_entreprise", "courriel_public", "telephone", "region")}),
        ("Page À propos", {"fields": ("photo", "nom_responsable", "titre_responsable", "parcours")}),
        ("Notifications", {"fields": ("courriel_notifications",)}),
        ("Protection des renseignements personnels", {"fields": ("responsable_rp",)}),
        ("Réservations", {"fields": ("delai_minimum_heures", "horizon_jours")}),
        ("Réseaux sociaux", {"fields": ("linkedin", "facebook")}),
    )

    def has_add_permission(self, request):
        return not Parametres.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        parametres = Parametres.charger()
        return redirect(reverse("admin:pages_parametres_change", args=[parametres.pk]))


@admin.register(AbonneInfolettre)
class AbonneInfolettreAdmin(admin.ModelAdmin):
    list_display = ("courriel", "actif", "confirme_le", "desabonne_le", "cree_le")
    list_filter = ("actif", "cree_le")
    search_fields = ("courriel",)
    readonly_fields = ("courriel", "consentement_le", "confirme_le", "desabonne_le", "cree_le")
    actions = ["exporter_csv"]

    def has_add_permission(self, request):
        return False

    @admin.action(description="Exporter les abonnés confirmés (CSV)")
    def exporter_csv(self, request, queryset):
        return reponse_csv(
            "abonnes_infolettre.csv",
            ["Courriel", "Confirmé le"],
            (
                [abonne.courriel, date_locale(abonne.confirme_le, "%Y-%m-%d")]
                for abonne in queryset.filter(actif=True)
            ),
        )