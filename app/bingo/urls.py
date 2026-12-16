from django.urls import path

from .views import (
    PlayersListAPI, PlayerCreateAPI, PlayerAddCardsAPI, CardsListAPI,
    BallsListAPI, BallsDrawAPI, CombinationsListAPI,
    WinnersListAPI, PublicWinnersAPI, WinnerDeclineAPI, PrizeStatusAPI, ConsolationDrawAPIView, log_page
)

urlpatterns = [
    path('players-list/', PlayersListAPI.as_view(), name='players-list'),
    path('player-create/', PlayerCreateAPI.as_view(), name='player-create'),
    path('player-add-cards/', PlayerAddCardsAPI.as_view(), name='player-add-cards'),
    path('cards-list/', CardsListAPI.as_view(), name='cards-list'),
    path('balls-list/', BallsListAPI.as_view(), name='balls-list'),
    path('balls-draw/', BallsDrawAPI.as_view(), name='balls-draw'),
    path('combinations-list/', CombinationsListAPI.as_view(), name='combinations-list'),
    path('winners-list/', WinnersListAPI.as_view(), name='winners-list'),
    path('winners-public/', PublicWinnersAPI.as_view(), name='winners-public'),
    path('winners-decline/<int:pk>/', WinnerDeclineAPI.as_view(), name='winners-decline'),
    path('log/', log_page, name='log'),
    path('prizes-status/', PrizeStatusAPI.as_view(), name='prizes-status'),
    path("consolation-draw/", ConsolationDrawAPIView.as_view(), name="consolation-draw"),
]
