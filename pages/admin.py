from django.contrib import admin
from .models import CategorieService, Service, TypeForfait, Forfait, Problematique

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