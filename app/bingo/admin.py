from django.contrib import admin
from .models import (Player, Card, Ball,
                     Combination, Winner, AvailableCombination)


class WinnerAdmin(admin.ModelAdmin):
    """Elenco vincitori leggibile: mostra anche il premio e se è stato rifiutato."""
    list_display = ('id', 'giocatore', 'matricola', 'cartella', 'type_of_win', 'declined', 'won_at')
    list_filter = ('type_of_win', 'declined')
    search_fields = ('player__username', 'player__numero_matricola', 'player__player_id')
    ordering = ('won_at',)

    @admin.display(description='Giocatore')
    def giocatore(self, obj):
        return obj.player.username

    @admin.display(description='Matricola')
    def matricola(self, obj):
        return obj.player.numero_matricola

    @admin.display(description='Cartella')
    def cartella(self, obj):
        return obj.card_id


class PlayerAdmin(admin.ModelAdmin):
    """Elenco giocatori con ricerca per nome, ID e matricola."""
    list_display = ('id', 'player_id', 'username', 'numero_matricola', 'numero_di_cartelle')
    search_fields = ('player_id', 'username', 'numero_matricola')


admin.site.register(Player, PlayerAdmin)
admin.site.register(Card)
admin.site.register(Ball)
admin.site.register(Combination)
admin.site.register(Winner, WinnerAdmin)
admin.site.register(AvailableCombination)
