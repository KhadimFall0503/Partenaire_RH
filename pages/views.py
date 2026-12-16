from django.db.models import Prefetch, Q
from django.views.generic import TemplateView, ListView, DetailView

from .models import CategorieService, Service, TypeForfait, Forfait, Problematique, Clientele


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