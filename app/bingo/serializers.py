from rest_framework import serializers
from .models import Player, Card, Ball, Combination, Winner


class PlayerGetSerializer(serializers.ModelSerializer):
    class Meta:
        model = Player
        fields = '__all__'


class PlayerPostSerializer(serializers.ModelSerializer):
    player_id = serializers.CharField(source='generate_player_id', read_only=True)

    class Meta:
        model = Player
        fields = '__all__'


class CardSerializer(serializers.ModelSerializer):
    player = PlayerGetSerializer(read_only=True)

    class Meta:
        model = Card
        fields = '__all__'


class PublicCardSerializer(serializers.ModelSerializer):
    """Cartella vista dallo studente: niente dati personali, solo numeri e segni."""
    # con quale codice sta entrando lo studente: "ID" o "matricola" (find_player prova prima l'ID)
    accesso = serializers.SerializerMethodField()

    def get_accesso(self, obj):
        code = self.context['request'].query_params.get('player_id')
        return 'ID' if obj.player.player_id == code else 'matricola'

    class Meta:
        model = Card
        fields = ('card_id', 'card', 'accesso')


class BallSerializer(serializers.ModelSerializer):
    number = serializers.IntegerField(read_only=True)
    drawn = serializers.BooleanField(read_only=True)
    drawn_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Ball
        fields = '__all__'


class CombinationSerializer(serializers.ModelSerializer):
    player = PlayerGetSerializer(read_only=True)
    card = CardSerializer(read_only=True)
    ball = BallSerializer(read_only=True)

    class Meta:
        model = Combination
        fields = '__all__'


class WinnerSerializer(serializers.ModelSerializer):
    player = PlayerGetSerializer(read_only=True)
    card = CardSerializer(read_only=True)

    class Meta:
        model = Winner
        fields = '__all__'


class ConsolationCardSerializer(serializers.ModelSerializer):
    player_id = serializers.CharField(source='player.player_id')
    username = serializers.CharField(source='player.username')
    numero_matricola = serializers.CharField(source='player.numero_matricola')

    class Meta:
        model = Card
        fields = (
            'card_id',
            'player_id',
            'username',
            'numero_matricola',
        )
