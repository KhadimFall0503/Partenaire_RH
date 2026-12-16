from django.urls import path
from .views import AccueilView, ServicesView, ServiceDetailView, ForfaitsView, MissionsView

urlpatterns = [
    path("", AccueilView.as_view(), name="accueil"),
    path("services/", ServicesView.as_view(), name="services"),
    path("services/<slug:slug>/", ServiceDetailView.as_view(), name="service_detail"),
    path("forfaits/", ForfaitsView.as_view(), name="forfaits"),
    path("missions/", MissionsView.as_view(), name="missions"),
]