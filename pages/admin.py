import csv
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404,HttpResponse
from django.shortcuts import get_object_or_404,redirect
from django.urls import reverse,path
from django.contrib import admin
from django.utils.html import format_html
from django import forms

from .models import (
    CategorieRessource, CategorieService, DemandeContact, Forfait,
    Problematique, Ressource, Service, TypeForfait,Disponibilite, JourFerme, RendezVous,Diagnostic,DemandeSoumission,HistoriqueSoumission,
    Parametres,Page,AbonneInfolettre
    
)

# Titres de l'administration
admin.site.site_header = "Partenaire RH et opérations"
admin.site.site_title = "Administration"
admin.site.index_title = "Tableau de bord"


class ServiceInline(admin.TabularInline):
    model = Service
    fields = ("nom", "clientele", "ordre", "actif")
    extra = 0
    show_change_link = True


@admin.register(CategorieService)
class CategorieServiceAdmin(admin.ModelAdmin):
    list_display = ("nom", "ordre", "actif")
    list_editable = ("ordre", "actif")
    prepopulated_fields = {"slug": ("nom",)}
    inlines = [ServiceInline]


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("nom", "categorie", "clientele", "ordre", "actif")
    list_editable = ("ordre", "actif")
    list_filter = ("categorie", "clientele", "actif")
    search_fields = ("nom", "description")
    prepopulated_fields = {"slug": ("nom",)}


@admin.register(TypeForfait)
class TypeForfaitAdmin(admin.ModelAdmin):
    list_display = ("nom", "mis_en_avant", "ordre")
    list_editable = ("mis_en_avant", "ordre")
    prepopulated_fields = {"slug": ("nom",)}


@admin.register(Forfait)
class ForfaitAdmin(admin.ModelAdmin):
    list_display = ("nom", "type", "afficher_prix", "heures_par_mois", "actif")
    list_filter = ("type", "actif")
    prepopulated_fields = {"slug": ("nom",)}
    filter_horizontal = ("services",)


@admin.register(Problematique)
class ProblematiqueAdmin(admin.ModelAdmin):
    list_display = ("libelle", "clientele", "ordre", "actif")
    list_editable = ("ordre", "actif")
    list_filter = ("clientele", "actif")
    filter_horizontal = ("services",)


@admin.register(CategorieRessource)
class CategorieRessourceAdmin(admin.ModelAdmin):
    list_display = ("nom", "ordre")
    list_editable = ("ordre",)
    prepopulated_fields = {"slug": ("nom",)}


@admin.register(Ressource)
class RessourceAdmin(admin.ModelAdmin):
    list_display = ("titre", "type", "categorie", "date_publication", "publie")
    list_filter = ("type", "categorie", "clientele", "publie")
    list_editable = ("publie",)
    search_fields = ("titre", "resume", "contenu")
    prepopulated_fields = {"slug": ("titre",)}
    filter_horizontal = ("services",)
    date_hierarchy = "date_publication"
    fieldsets = (
        (None, {"fields": ("titre", "slug", "type", "categorie", "clientele")}),
        ("Contenu", {"fields": ("resume", "image", "contenu", "fichier", "nb_pages")}),
        ("Publication", {"fields": ("services", "date_publication", "publie")}),
    )


@admin.register(DemandeContact)
class DemandeContactAdmin(admin.ModelAdmin):
    list_display = ("numero", "organisation", "type_organisation", "objet", "statut_badge", "cree_le")
    list_display_links = ("numero", "organisation")
    list_filter = ("type_organisation", "secteur", "cree_le")
    search_fields = ("nom", "organisation", "courriel", "objet", "description")
    readonly_fields = ("cree_le", "consentement_le")
    actions = ["exporter_csv", "marquer_lue", "marquer_repondue"]
    fieldsets = (
        ("Demandeur", {"fields": ("nom", "organisation", "courriel", "telephone")}),
        ("Organisation", {"fields": ("type_organisation", "secteur", "taille", "moyen_communication")}),
        ("Demande", {"fields": ("objet", "description")}),
        ("Suivi", {"fields": ("statut", "note_interne", "cree_le", "consentement_le")}),
    )

    # Les demandes viennent du site : pas de bouton « Ajouter »
    def has_add_permission(self, request):
        return False

    @admin.display(description="Statut", ordering="statut")
    def statut_badge(self, obj):
        return format_html(
            '<span class="rh-badge rh-badge--{}">{}</span>', obj.statut, obj.get_statut_display()
        )

    def changelist_view(self, request, extra_context=None):
        statut_actif = request.GET.get("statut__exact", "")
        onglets = [{"libelle": "Toutes", "nb": DemandeContact.objects.count(),
                    "url": "?", "actif": not statut_actif}]
        for valeur, libelle in DemandeContact.Statut.choices:
            onglets.append({
                "libelle": libelle,
                "nb": DemandeContact.objects.filter(statut=valeur).count(),
                "url": f"?statut__exact={valeur}",
                "actif": statut_actif == valeur,
            })
        extra_context = {**(extra_context or {}), "onglets": onglets, "title": "Demandes de contact"}
        return super().changelist_view(request, extra_context=extra_context)

    # Bouton « Exporter (CSV) » en haut à droite
    def get_urls(self):
        urls = [
            path("export/", self.admin_site.admin_view(self.exporter_tout),
                 name="pages_demandecontact_export"),
        ]
        return urls + super().get_urls()

    def exporter_tout(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        qs = DemandeContact.objects.all()
        statut = request.GET.get("statut__exact")
        if statut:
            qs = qs.filter(statut=statut)
        return self._csv(qs)

    @admin.action(description="Exporter la sélection (CSV)")
    def exporter_csv(self, request, queryset):
        return self._csv(queryset)

    def _csv(self, queryset):
        reponse = HttpResponse(content_type="text/csv; charset=utf-8")
        reponse["Content-Disposition"] = 'attachment; filename="demandes_contact.csv"'
        reponse.write("\ufeff")
        writer = csv.writer(reponse, delimiter=";")
        writer.writerow(["Numéro", "Reçue le", "Nom", "Organisation", "Courriel",
                         "Téléphone", "Type", "Objet", "Statut"])
        for d in queryset:
            writer.writerow([
                d.numero, d.cree_le.strftime("%Y-%m-%d %H:%M"), d.nom, d.organisation,
                d.courriel, d.telephone, d.type_organisation, d.objet, d.get_statut_display(),
            ])
        return reponse

    @admin.action(description="Marquer comme lue")
    def marquer_lue(self, request, queryset):
        queryset.update(statut=DemandeContact.Statut.LUE)

    @admin.action(description="Marquer comme répondue")
    def marquer_repondue(self, request, queryset):
        queryset.update(statut=DemandeContact.Statut.REPONDUE)
        
@admin.register(Disponibilite)
class DisponibiliteAdmin(admin.ModelAdmin):
    list_display = ("jour_semaine", "heure_debut", "heure_fin", "actif")
    list_editable = ("heure_debut", "heure_fin", "actif")
    list_filter = ("jour_semaine", "actif")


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
    list_display = ("numero", "quand_affiche", "organisation", "type_organisation", "mode", "statut_badge")
    list_display_links = ("numero", "organisation")
    list_filter = ("statut", "mode", "type_organisation", "debut")
    search_fields = ("nom", "organisation", "courriel", "besoin")
    date_hierarchy = "debut"
    readonly_fields = ("jeton", "cree_le", "consentement_le")
    actions = ["marquer_termine", "marquer_annule"]
    form = RendezVousAdminForm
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
        return format_html('<span class="rh-badge rh-badge--{}">{}</span>', obj.statut, obj.get_statut_display())

    @admin.action(description="Marquer comme terminé")
    def marquer_termine(self, request, queryset):
        queryset.update(statut=RendezVous.Statut.TERMINE, plage_reservee=None)

    @admin.action(description="Marquer comme annulé")
    def marquer_annule(self, request, queryset):
        queryset.update(statut=RendezVous.Statut.ANNULE, plage_reservee=None)
        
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
        return format_html(
            '<span class="rh-badge rh-badge--{}">{}</span>', obj.statut, obj.get_statut_display()
        )

    @admin.action(description="Marquer comme lu")
    def marquer_lu(self, request, queryset):
        queryset.update(statut=Diagnostic.Statut.LU)
        
        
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
    list_display = ("numero", "organisation", "type_organisation", "service", "statut_badge", "cree_le")
    list_display_links = ("numero", "organisation")
    list_filter = ("type_organisation", "intervention", "budget", "cree_le")
    search_fields = ("nom", "organisation", "courriel", "description")
    list_select_related = ("service",)
    inlines = [HistoriqueSoumissionInline]
    actions = ["exporter_csv", "passer_en_analyse", "marquer_proposition_envoyee"]
    readonly_fields = ("cree_le", "consentement_le", "piece_jointe")
    fieldsets = (
        ("Demandeur", {"fields": ("nom", "organisation", "courriel", "telephone", "type_organisation", "nb_personnes")}),
        ("Mandat", {"fields": ("service", "intervention", "echeancier", "budget", "description", "piece_jointe")}),
        ("Suivi", {"fields": ("statut", "note_interne", "cree_le", "consentement_le")}),
    )

    def has_add_permission(self, request):
        return False

    @admin.display(description="Statut", ordering="statut")
    def statut_badge(self, obj):
        return format_html('<span class="rh-badge rh-badge--{}">{}</span>', obj.statut, obj.get_statut_display())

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
        statut_actif = request.GET.get("statut__exact", "")
        onglets = [{"libelle": "Toutes", "nb": DemandeSoumission.objects.count(),
                    "url": "?", "actif": not statut_actif}]
        for valeur, libelle in DemandeSoumission.Statut.choices:
            onglets.append({
                "libelle": libelle,
                "nb": DemandeSoumission.objects.filter(statut=valeur).count(),
                "url": f"?statut__exact={valeur}",
                "actif": statut_actif == valeur,
            })
        extra_context = {
            **(extra_context or {}),
            "onglets": onglets,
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
        queryset = DemandeSoumission.objects.select_related("service")
        statut = request.GET.get("statut__exact")
        if statut:
            queryset = queryset.filter(statut=statut)
        return self._csv(queryset)

    @admin.action(description="Exporter la sélection (CSV)")
    def exporter_csv(self, request, queryset):
        return self._csv(queryset.select_related("service"))

    def _csv(self, queryset):
        reponse = HttpResponse(content_type="text/csv; charset=utf-8")
        reponse["Content-Disposition"] = 'attachment; filename="demandes_soumission.csv"'
        reponse.write("\ufeff")
        writer = csv.writer(reponse, delimiter=";")
        writer.writerow(["Numéro", "Reçue le", "Nom", "Organisation", "Courriel", "Téléphone", "Type",
                         "Personnes", "Service", "Intervention", "Échéancier", "Budget", "Statut"])
        for d in queryset:
            writer.writerow([
                d.numero, d.cree_le.strftime("%Y-%m-%d %H:%M"), d.nom, d.organisation, d.courriel,
                d.telephone, d.type_organisation, d.nb_personnes, d.service.nom if d.service else "",
                d.get_intervention_display(), d.echeancier, d.get_budget_display(), d.get_statut_display(),
            ])
        return reponse
    
@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ("titre", "slug", "publie", "mis_a_jour", "voir")
    list_editable = ("publie",)
    prepopulated_fields = {"slug": ("titre",)}
    search_fields = ("titre", "contenu")

    @admin.display(description="Sur le site")
    def voir(self, obj):
        return format_html('<a href="{}" target="_blank" rel="noopener">Voir ↗</a>', obj.get_absolute_url())


@admin.register(Parametres)
class ParametresAdmin(admin.ModelAdmin):
    fieldsets = (
        ("Entreprise", {"fields": ("nom_entreprise", "courriel_public", "telephone", "region")}),
        ("Notifications", {"fields": ("courriel_notifications",)}),
        ("Loi 25", {"fields": ("responsable_rp",)}),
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
        reponse = HttpResponse(content_type="text/csv; charset=utf-8")
        reponse["Content-Disposition"] = 'attachment; filename="abonnes_infolettre.csv"'
        reponse.write("\ufeff")
        writer = csv.writer(reponse, delimiter=";")
        writer.writerow(["Courriel", "Confirmé le"])
        for abonne in queryset.filter(actif=True):
            writer.writerow([abonne.courriel, abonne.confirme_le.strftime("%Y-%m-%d") if abonne.confirme_le else ""])
        return reponse