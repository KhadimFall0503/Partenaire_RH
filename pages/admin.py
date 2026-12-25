import csv
from django.core.exceptions import PermissionDenied
from django.urls import path
from django.contrib import admin
from django.http import HttpResponse
from django.utils.html import format_html

from .models import (
    CategorieRessource, CategorieService, DemandeContact, Forfait,
    Problematique, Ressource, Service, TypeForfait,Disponibilite, JourFerme, RendezVous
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


@admin.register(RendezVous)
class RendezVousAdmin(admin.ModelAdmin):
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
        return format_html('<span class="rh-badge rh-badge--{}">{}</span>', obj.statut, obj.get_statut_display())

    @admin.action(description="Marquer comme terminé")
    def marquer_termine(self, request, queryset):
        queryset.update(statut=RendezVous.Statut.TERMINE)

    @admin.action(description="Marquer comme annulé")
    def marquer_annule(self, request, queryset):
        queryset.update(statut=RendezVous.Statut.ANNULE)