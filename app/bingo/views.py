import random
from django.utils import timezone
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, generics, filters

from .constants import (AMBO, TERNA, QUATERNA, CINQUINA,
                        TOMBOLA, AMBO_WINNERS, TERNA_WINNERS,
                        QUATERNA_WINNERS, CINQUINA_WINNERS, TOMBOLA_WINNERS)
from .models import (Player, Card, Ball,
                     Combination, Winner, AvailableCombination)
from .serializers import (PlayerGetSerializer, PlayerPostSerializer, PublicCardSerializer,
                          BallSerializer, CombinationSerializer,
                          WinnerSerializer, ConsolationCardSerializer)
from .utils import generate_card, check_win_n, check_win_tombola


# premio che viene subito prima: chi lo ha non rifiutato non può vincere quello dopo (ma può vincere i successivi)
PREVIOUS_PRIZE = {TERNA: AMBO, QUATERNA: TERNA, CINQUINA: QUATERNA, TOMBOLA: CINQUINA}


def can_become_winner(player, prize, open_prizes):
    """Un premio va a un giocatore solo se a inizio estrazione c'erano ancora posti per quel premio
    (open_prizes), se il giocatore non ha già vinto lo stesso premio e non ha non rifiutato quello subito prima.
    Con lo stesso numero possono vincere anche più persone dei posti rimasti: gli eccedenti si rifiutano a mano."""
    if prize not in open_prizes:
        return False
    blocked = [prize]
    if prize in PREVIOUS_PRIZE:
        blocked.append(PREVIOUS_PRIZE[prize])
    return not Winner.objects.filter(player=player, declined=False, type_of_win__in=blocked).exists()


def find_player(code):
    """Giocatore dal codice scritto dallo studente: prima l'ID, se non c'è la matricola."""
    if not code:
        return None
    return (Player.objects.filter(player_id=code).first()
            or Player.objects.filter(numero_matricola=code).first())


PRIZE_LIMITS = {AMBO: AMBO_WINNERS, TERNA: TERNA_WINNERS, QUATERNA: QUATERNA_WINNERS,
                CINQUINA: CINQUINA_WINNERS, TOMBOLA: TOMBOLA_WINNERS}


class PlayersListAPI(generics.ListAPIView):
    """
    List all users, with the possibility of filtering by player id, username and numero_matricola.
    Only Admin users can see all the players, while normal users can only see their own data.
    """
    permission_classes = [IsAdminUser]
    serializer_class = PlayerGetSerializer
    queryset = Player.objects.all()
    filter_backends = [filters.SearchFilter]
    search_fields = ['player_id', 'username', 'numero_matricola']


class PlayerCreateAPI(APIView):
    """
    Create a new user.
    Only Admin users can create new users.
    """
    permission_classes = [IsAdminUser]
    serializer_class = PlayerPostSerializer

    def post(self, request):
        serializer = self.serializer_class(data=request.data)
        if serializer.is_valid():
            serializer.save()
            print("debug")
            data = dict(serializer.data)
            # create a card for the new user
            player = Player.objects.get(player_id=data['player_id'])
            for i in range(player.numero_di_cartelle):
                Card.objects.create(player=player, card=generate_card())
            # giocatori il cui ID è stato cambiato perché coincideva con la matricola appena inserita
            if serializer.instance.changed_ids:
                data['id_cambiati'] = serializer.instance.changed_ids
            return Response(data, status=status.HTTP_201_CREATED)
        else:
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PlayerAddCardsAPI(APIView):
    """
    Aggiunge cartelle a un giocatore già iscritto, cercato per ID o matricola.
    Le cartelle nuove partono con già segnati i numeri usciti, come se ci fossero state dall'inizio.
    Only Admin users can do this.
    """
    permission_classes = [IsAdminUser]

    def post(self, request):
        player = find_player(str(request.data.get('player', '')).strip())
        if player is None:
            return Response({"detail": "Giocatore non trovato."}, status=status.HTTP_404_NOT_FOUND)
        try:
            how_many = int(request.data.get('numero_di_cartelle', 1))
        except (TypeError, ValueError):
            how_many = 0
        if how_many < 1:
            return Response({"detail": "Il numero di cartelle deve essere almeno 1."}, status=status.HTTP_400_BAD_REQUEST)
        drawn = {str(ball.number) for ball in Ball.objects.filter(drawn=True)}
        for _ in range(how_many):
            card = generate_card()
            for row in card:
                for cell in row:
                    if cell.get('number') in drawn:
                        cell['crossed_out'] = True
            Card.objects.create(player=player, card=card)
        player.numero_di_cartelle += how_many
        player.save()
        return Response({"username": player.username, "player_id": player.player_id,
                         "cartelle": player.numero_di_cartelle}, status=status.HTTP_201_CREATED)


class CardsListAPI(generics.ListAPIView):
    """
    Cards of one player. The exact player_id (or matricola) is required: without it nothing is returned.
    Only numbers and crossed-out flags are exposed, never names or matricola.
    """
    serializer_class = PublicCardSerializer

    def get_queryset(self):
        player_id = self.request.query_params.get('player_id', None)
        if not player_id:
            return Card.objects.none()
        player = find_player(player_id)
        return Card.objects.filter(player=player) if player else Card.objects.none()


class BallsListAPI(generics.ListAPIView):
    """
    List of all balls drawn.
    """
    serializer_class = BallSerializer
    queryset = Ball.objects.all()
    filter_backends = [filters.SearchFilter]
    search_fields = ['number']

    def get_queryset(self):
        queryset = Ball.objects.all()
        queryset = queryset.filter(drawn=True).order_by('drawn_at')
        return queryset


class BallsDrawAPI(APIView):
    """
    Draw a new ball.
    """
    permission_classes = [IsAdminUser]
    serializer_class = BallSerializer

    # TODO: Optimize the entire process and test it properly.
    def post(self, request):
        # non si estrae finché ci sono vincitori in più dei posti: vanno prima rifiutati dalla Regia
        # (con un nuovo numero l'elenco della Regia mostra solo i vincitori dell'ultimo, e gli extra sparirebbero)
        excess = [prize for prize, limit in PRIZE_LIMITS.items()
                  if Winner.objects.filter(type_of_win=prize, declined=False).count() > limit]
        if excess:
            return Response({"detail": "Prima rifiuta i vincitori in più: " + ", ".join(excess)},
                            status=status.HTTP_409_CONFLICT)
        # pick a random ball
        # premi che a inizio estrazione hanno ancora posti: chi vince con questo numero li prende tutti,
        # anche oltre il tetto (gli eccedenti si rifiutano a mano dalla Regia)
        open_prizes = {prize for prize, limit in PRIZE_LIMITS.items()
                       if Winner.objects.filter(type_of_win=prize, declined=False).count() < limit}
        balls_objects = list(Ball.objects.filter(drawn=False))
        random_ball = random.choice(balls_objects)

        # set the status of the ball as drawn
        random_ball.drawn = True
        random_ball.drawn_at = timezone.now()
        random_ball.save()

        # check if the new ball is part of any combination
        for card in Card.objects.all():
            for row in card.card:
                for element in row:
                    if element == {'number': str(random_ball.number), 'crossed_out': False}:
                        element['crossed_out'] = True
                        card.save()

            # check if the card has won
            if (
                    check_win_n(card.card, 2)
                    and not card.won_ambo
                    and AvailableCombination.is_available('ambo')
            ):
                Combination.objects.create(player=card.player, card=card, combination=AMBO, won=True,
                                           won_at=timezone.now())
                card.won_ambo = True
                card.save()
                if can_become_winner(card.player, AMBO, open_prizes):
                    Winner.objects.create(player=card.player, card=card, type_of_win=AMBO, won_at=timezone.now())
                print(f'Player {card.player.username} ha fatto AMBO!')
            if (
                    check_win_n(card.card, 3)
                    and not card.won_terno
                    and AvailableCombination.is_available('terna')
            ):
                Combination.objects.create(player=card.player, card=card, combination=TERNA, won=True,
                                           won_at=timezone.now())
                card.won_terno = True
                card.save()
                if can_become_winner(card.player, TERNA, open_prizes):
                    Winner.objects.create(player=card.player, card=card, type_of_win=TERNA, won_at=timezone.now())
                print(f'Player {card.player.username} ha fatto TERNA!')
            if (
                    check_win_n(card.card, 4)
                    and not card.won_quaterna
                    and AvailableCombination.is_available('quaterna')
            ):
                Combination.objects.create(player=card.player, card=card, combination=QUATERNA, won=True,
                                           won_at=timezone.now())
                card.won_quaterna = True
                card.save()
                if can_become_winner(card.player, QUATERNA, open_prizes):
                    Winner.objects.create(player=card.player, card=card, type_of_win=QUATERNA, won_at=timezone.now())
                print(f'Player {card.player.username} ha fatto QUATERNA!')
            if (
                    check_win_n(card.card, 5)
                    and not card.won_cinquina
                    and AvailableCombination.is_available('cinquina')
            ):
                Combination.objects.create(player=card.player, card=card, combination=CINQUINA, won=True,
                                           won_at=timezone.now())
                card.won_cinquina = True
                card.save()
                if can_become_winner(card.player, CINQUINA, open_prizes):
                    Winner.objects.create(player=card.player, card=card, type_of_win=CINQUINA, won_at=timezone.now())
                print(f'Player {card.player.username} ha fatto CINQUINA!')
            if check_win_tombola(card.card) and not card.won_tombola:
                Combination.objects.create(player=card.player, card=card, combination=TOMBOLA, won=True,
                                           won_at=timezone.now())
                card.won_tombola = True
                card.save()
                if can_become_winner(card.player, TOMBOLA, open_prizes):
                    Winner.objects.create(player=card.player, card=card, type_of_win=TOMBOLA, won_at=timezone.now())
                print(f'Player {card.player.username} ha fatto TOMBOLA!')
        serializer = self.serializer_class(random_ball)
        return Response(serializer.data, status=status.HTTP_200_OK)


class CombinationsListAPI(generics.ListAPIView):
    """
    List of all combinations.
    Only Admin users can see all the combinations.
    """
    permission_classes = [IsAdminUser]
    serializer_class = CombinationSerializer
    queryset = Combination.objects.all()
    filter_backends = [filters.SearchFilter]
    search_fields = ['combination_id', 'card__card_id', 'card__player__player_id', 'card__player__username',
                     'card__player__numero_matricola', 'ball__ball_id', 'ball__number']


class WinnersListAPI(generics.ListAPIView):
    """
    List of all winners.
    Only Admin users can see all the winners. With ?latest=1 only those of the last drawn number.
    """
    permission_classes = [IsAdminUser]
    serializer_class = WinnerSerializer
    queryset = Winner.objects.filter(declined=False)
    filter_backends = [filters.SearchFilter]
    search_fields = ['card__card_id', 'card__player__player_id', 'card__player__username',
                     'card__player__numero_matricola', 'type_of_win']

    def get_queryset(self):
        queryset = Winner.objects.filter(declined=False)
        # ?latest=1 -> solo chi ha vinto con l'ultimo numero estratto (o è subentrato dopo un rifiuto)
        if self.request.query_params.get('latest'):
            last_ball = Ball.objects.filter(drawn=True).order_by('-drawn_at').first()
            if last_ball is None:
                return queryset.none()
            queryset = queryset.filter(won_at__gte=last_ball.drawn_at)
        return queryset


class PublicWinnersAPI(APIView):
    """
    Vincitori per il proiettore, pubblico: solo premio e numero di cartella, mai nomi, matricole o ID.
    """
    permission_classes = [AllowAny]

    def get(self, request):
        winners = Winner.objects.filter(declined=False).order_by('won_at')
        return Response([{"type_of_win": w.type_of_win, "card": w.card_id} for w in winners])


class WinnerDeclineAPI(APIView):
    """
    Il vincitore rifiuta il premio: il posto si libera e il giocatore può vincere i premi successivi.
    Only Admin users can do this.
    """
    permission_classes = [IsAdminUser]

    def post(self, request, pk):
        try:
            winner = Winner.objects.get(pk=pk)
        except Winner.DoesNotExist:
            return Response({"detail": "Vincitore non trovato."}, status=status.HTTP_404_NOT_FOUND)
        winner.declined = True
        winner.save()
        return Response({"id": winner.pk, "declined": True})


class PrizeStatusAPI(APIView):
    """
    Stato dei premi, pubblico: per ogni premio dice se i posti sono finiti ("full")
    se questo giocatore ha accettato il premio subito prima ("blocked"), se lo ha vinto ("won") o rifiutato ("declined").
    Nessun nome: solo vero/falso e due numeri (vincitori attuali e posti).
    """
    permission_classes = [AllowAny]

    def get(self, request):
        player_id = request.query_params.get('player_id')
        player = find_player(player_id)
        result = {}
        for prize, limit in PRIZE_LIMITS.items():
            full = Winner.objects.filter(type_of_win=prize, declined=False).count() >= limit
            previous = PREVIOUS_PRIZE.get(prize)
            blocked = bool(player and previous and
                           Winner.objects.filter(player=player, type_of_win=previous, declined=False).exists())
            mine = Winner.objects.filter(player=player, type_of_win=prize) if player else Winner.objects.none()
            result[prize] = {
                "count": Winner.objects.filter(type_of_win=prize, declined=False).count(),
                "limit": limit,
                "full": full,
                "blocked": blocked,
                "won": mine.filter(declined=False).exists(),
                "declined": mine.filter(declined=True).exists(),
            }
        return Response(result)


class ConsolationDrawAPIView(APIView):
    """
    GET: draw a random card eligible for the consolation prize.
    """
    permission_classes = [IsAdminUser]
    serializer_class = ConsolationCardSerializer

    def get(self, request):
        card = Card.draw_consolation_card()

        if card is None:
            return Response(
                {"detail": "No eligible card found for consolation prize."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = self.serializer_class(card)
        return Response(serializer.data, status=status.HTTP_200_OK)


PRIZE_ORDER = [AMBO, TERNA, QUATERNA, CINQUINA, TOMBOLA]


@staff_member_required
def log_page(request):
    """
    Pagina di log per chi conduce: ogni estrazione ha il suo blocco, con le combinazioni fatte con quel numero
    e l'esito (vincitore, rifiutato, non assegnato). Si aggiorna da sola ogni 5 secondi. Solo staff/admin.
    """
    balls = list(Ball.objects.filter(drawn=True).order_by('drawn_at'))
    combos = list(Combination.objects.filter(won=True).select_related('player', 'card').order_by('won_at', 'card_id'))
    winners = {(w.card_id, w.type_of_win): w for w in Winner.objects.all()}

    draws = []
    for i, ball in enumerate(balls):
        end = balls[i + 1].drawn_at if i + 1 < len(balls) else None
        events = []
        for combo in combos:
            if combo.won_at is None or combo.won_at < ball.drawn_at or (end is not None and combo.won_at >= end):
                continue
            winner = winners.get((combo.card_id, combo.combination))
            if winner is None:
                state = 'excluded'
            elif winner.declined:
                state = 'declined'
            else:
                state = 'won'
            events.append({'prize': combo.combination, 'player': combo.player.username,
                           'card': combo.card_id, 'state': state})
        events.sort(key=lambda e: PRIZE_ORDER.index(e['prize']) if e['prize'] in PRIZE_ORDER else 0)
        draws.append({'n': i + 1, 'number': ball.number, 'time': ball.drawn_at, 'events': events})

    totals = [{'prize': p, 'count': Winner.objects.filter(type_of_win=p, declined=False).count(),
               'limit': PRIZE_LIMITS[p]} for p in PRIZE_ORDER]
    return render(request, 'bingo/log.html', {'draws': list(reversed(draws)), 'totals': totals})
