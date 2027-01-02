DOMINIO = "homelauncher"
ENDERECO = "/homelauncher"              # pagina em tela cheia, sem nada do Home Assistant em volta
PAINEL = "homelauncher-painel"          # item da barra lateral; nao pode ter o mesmo nome da pagina
CONFIG = "homelauncher/casa.json"       # opcional, dentro da pasta de configuracao do Home Assistant
RECARREGOU = "homelauncher_recarregou"  # sinal interno
PUBLICOS = ("light.", "climate.", "weather.")

# Geladeira e lavadora (LG ThinQ), so para olhar: papel -> (dominio, finais do nome da entidade em portugues e ingles).
APARELHOS = {
    "geladeira": ("REFRIGERATOR", {
        "porta": ("binary_sensor", ("_porta", "_door")),
        "expresso": ("switch", ("_modo_expresso", "_express_mode", "_ice_plus")),
        "resfriamento": ("switch", ("_resfriamento_expresso", "_express_cool")),
        "filtro": ("sensor", ("_filtro_de_agua", "_water_filter"))}),
    "lavadora": ("WASHER", {
        "status": ("sensor", ("_status_atual", "_current_status")),
        "falta": ("sensor", ("_tempo_restante", "_remaining_time")),
        "ciclos": ("sensor", ("_ciclos", "_cycles"))}),
}
# Termometro: aparelho destas integracoes que mede temperatura e nao faz mais nada (ar e tomada tambem medem).
TERMOMETROS = {"tuya", "tuya_local", "zha", "mqtt", "bthome"}
MEDIDAS = {"temperature": "temperatura", "humidity": "umidade", "battery": "bateria"}
PILHA = ("bateria", "battery")     # sem porcentagem, a pilha da Tuya vem como lista: low, middle, high
NAO_TERMOMETRO = {"climate", "fan", "humidifier", "light", "media_player", "switch", "vacuum", "water_heater", "weather"}
# play_media so abre video do YouTube ou entrada da propria TV (HDMI): nada de app ou endereco qualquer
ABRE = r"vnd\.youtube://[\w-]{11}|content://android\.media\.tv/passthrough/[\w.%-]+"
# Os apps que o controle da TV abre, e as teclas dele. text: escreve no campo que estiver aberto na TV.
APPS = {"com.google.android.youtube.tv", "com.netflix.ninja", "com.amazon.amazonvideo.livingroom"}
TECLAS = r"HOME|BACK|DPAD_(?:UP|DOWN|LEFT|RIGHT|CENTER)|SETTINGS|DEL|MEDIA_REWIND|MEDIA_FAST_FORWARD|text:.{1,200}"
COMANDOS = {
    "light": {"turn_on": {"brightness_pct", "color_temp_kelvin", "hs_color"}, "turn_off": set()},
    "climate": {"turn_on": set(), "turn_off": set(), "set_temperature": {"temperature"}, "set_hvac_mode": {"hvac_mode"},
                "set_fan_mode": {"fan_mode"}, "set_swing_mode": {"swing_mode"},
                "set_swing_horizontal_mode": {"swing_horizontal_mode"}},
    "media_player": {"turn_on": set(), "turn_off": set(), "media_play": set(), "media_pause": set(), "media_play_pause": set(),
                     "volume_up": set(), "volume_down": set(), "volume_set": {"volume_level"}, "volume_mute": {"is_volume_muted"},
                     "play_media": {"media_content_type", "media_content_id"}},
    "remote": {"send_command": {"command"}},
}
