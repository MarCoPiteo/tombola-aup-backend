from django.contrib import admin
from .models import (Player, Card, Ball,
                     Combination, Winner, AvailableCombination)


class WinnerAdmin(admin.ModelAdmin):
    """Elenco vincitori leggibile: mostra anche il premio e se è stato rifiutato."""
    list_display = ('id', 'giocatore', 'cartella', 'type_of_win', 'declined', 'won_at')
    list_filter = ('type_of_win', 'declined')
    ordering = ('won_at',)

    @admin.display(description='Giocatore')
    def giocatore(self, obj):
        return obj.player.username

    @admin.display(description='Cartella')
    def cartella(self, obj):
        return obj.card_id


admin.site.register(Player)
admin.site.register(Card)
admin.site.register(Ball)
admin.site.register(Combination)
admin.site.register(Winner, WinnerAdmin)
admin.site.register(AvailableCombination)