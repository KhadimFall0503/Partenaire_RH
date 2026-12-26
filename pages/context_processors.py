from .models import Parametres


def parametres(request):
    return {"parametres": Parametres.charger()}