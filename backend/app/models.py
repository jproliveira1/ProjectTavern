from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    # Admins cadastram e editam endgames (scripts/make_admin.py liga e desliga)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # False = conta desativada pela moderação: não entra, e os clears somem das listas
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    # Tokens emitidos antes desta hora deixam de valer (troca de senha = sair de todos os aparelhos)
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    clears: Mapped[list["Clear"]] = relationship(back_populates="user")


class Endgame(Base):
    __tablename__ = "endgames"
    # a mesma rotação não pode ser cadastrada duas vezes
    __table_args__ = (Index("uq_endgames_mode_starts_at", "mode", "starts_at", unique=True),)

    id: Mapped[int] = mapped_column(primary_key=True)
    mode: Mapped[str] = mapped_column(String(50))  # ex.: "Memory of Chaos"
    season: Mapped[str] = mapped_column(String(100))  # versão/temporada
    starts_at: Mapped[date | None] = mapped_column(Date)
    ends_at: Mapped[date | None] = mapped_column(Date)
    rules: Mapped[str | None] = mapped_column(Text)
    theme: Mapped[str | None] = mapped_column(String(100))  # nome da iteração no jogo, ex.: "Echo of Darkness"
    # Efeitos do desafio: [{"kind": "fixed" ou "choice", "side": null ou 1-3, "name": ..., "desc": ...}]
    # "choice" = opções de buff entre as quais o jogador escolhe; side = node a que a opção vale (null = todos)
    effects: Mapped[list | None] = mapped_column(JSON)
    source_group: Mapped[int | None]  # GroupID da iteração do jogo importada (scripts/import_enemies.py)

    clears: Mapped[list["Clear"]] = relationship(back_populates="endgame")
    nodes: Mapped[list["EndgameNode"]] = relationship(
        back_populates="endgame", cascade="all, delete-orphan", order_by="EndgameNode.side"
    )


class Enemy(Base):
    """Inimigo do jogo. O id é o MonsterID do próprio jogo (scripts/import_enemies.py)."""

    __tablename__ = "enemies"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(150))
    rank: Mapped[str] = mapped_column(String(20))  # Minion, Elite, LittleBoss ou BigBoss
    weaknesses: Mapped[list] = mapped_column(JSON, default=list)  # ex.: ["Fire", "Wind"]
    resistances: Mapped[dict] = mapped_column(JSON, default=dict)  # ex.: {"Ice": 0.2}
    icon: Mapped[str | None] = mapped_column(String(200))  # ex.: icon/monster/3024030.png


class EndgameNode(Base):
    """Um node (lado) de um endgame: nível, elementos sugeridos e as ondas de inimigos."""

    __tablename__ = "endgame_nodes"
    __table_args__ = (
        CheckConstraint("side IN (1, 2, 3)", name="ck_endgame_nodes_side"),
        UniqueConstraint("endgame_id", "side", name="uq_endgame_nodes_side"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    endgame_id: Mapped[int] = mapped_column(ForeignKey("endgames.id", ondelete="CASCADE"))
    side: Mapped[int] = mapped_column(SmallInteger)  # 3 = node do Starward Mode
    level: Mapped[int | None] = mapped_column(SmallInteger)
    recommended_elements: Mapped[list] = mapped_column(JSON, default=list)

    endgame: Mapped["Endgame"] = relationship(back_populates="nodes")
    enemies: Mapped[list["EndgameNodeEnemy"]] = relationship(
        back_populates="node",
        cascade="all, delete-orphan",
        order_by="(EndgameNodeEnemy.wave, EndgameNodeEnemy.position)",
    )


class EndgameNodeEnemy(Base):
    __tablename__ = "endgame_node_enemies"
    __table_args__ = (UniqueConstraint("node_id", "wave", "position", name="uq_endgame_node_enemies_position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    node_id: Mapped[int] = mapped_column(ForeignKey("endgame_nodes.id", ondelete="CASCADE"))
    wave: Mapped[int] = mapped_column(SmallInteger)  # 1 = primeira onda
    position: Mapped[int] = mapped_column(SmallInteger)
    enemy_id: Mapped[int] = mapped_column(ForeignKey("enemies.id"))
    # Atributos neste estágio (o mesmo inimigo tem HP diferente em cada node e iteração)
    hp: Mapped[int | None]
    speed: Mapped[int | None]
    toughness: Mapped[int | None]

    node: Mapped["EndgameNode"] = relationship(back_populates="enemies")
    enemy: Mapped["Enemy"] = relationship()


class Character(Base):
    __tablename__ = "characters"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    element: Mapped[str] = mapped_column(String(20))
    path: Mapped[str] = mapped_column(String(30))
    rarity: Mapped[int] = mapped_column(SmallInteger)
    icon: Mapped[str | None] = mapped_column(String(200))  # caminho relativo no StarRailRes, ex.: icon/character/1001.png


class LightCone(Base):
    __tablename__ = "light_cones"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    path: Mapped[str] = mapped_column(String(30))
    rarity: Mapped[int] = mapped_column(SmallInteger)
    icon: Mapped[str | None] = mapped_column(String(200))


class RelicSet(Base):
    __tablename__ = "relic_sets"
    __table_args__ = (CheckConstraint("kind IN ('relic', 'ornament')", name="ck_relic_sets_kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(10))  # 'relic' ou 'ornament'
    icon: Mapped[str | None] = mapped_column(String(200))


class Clear(Base):
    __tablename__ = "clears"
    __table_args__ = (CheckConstraint("stars BETWEEN 0 AND 3", name="ck_clears_stars"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    endgame_id: Mapped[int] = mapped_column(ForeignKey("endgames.id"))
    # True = versão Starward Mode do estágio mais difícil (3 equipes em vez de 2)
    starward: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # Total do clear: soma dos nodes (ciclos no Memory of Chaos, pontos nos outros modos).
    # Calculado pela API a partir de `nodes`; fica aqui para ordenar o ranking direto no banco.
    score: Mapped[int | None]
    stars: Mapped[int | None] = mapped_column(SmallInteger)  # estrelas obtidas no estágio (0 a 3)
    video_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="clears")
    endgame: Mapped["Endgame"] = relationship(back_populates="clears")
    characters: Mapped[list["ClearCharacter"]] = relationship(
        back_populates="clear", cascade="all, delete-orphan"
    )
    nodes: Mapped[list["ClearNode"]] = relationship(
        back_populates="clear", cascade="all, delete-orphan", order_by="ClearNode.side"
    )


class ClearNode(Base):
    """Pontuação de uma equipe (node) do clear: ciclos ou pontos, conforme o modo."""

    __tablename__ = "clear_nodes"
    __table_args__ = (
        CheckConstraint("side IN (1, 2, 3)", name="ck_clear_nodes_side"),
        CheckConstraint("score >= 0", name="ck_clear_nodes_score"),
        UniqueConstraint("clear_id", "side", name="uq_clear_nodes_side"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clear_id: Mapped[int] = mapped_column(ForeignKey("clears.id", ondelete="CASCADE"))
    side: Mapped[int] = mapped_column(SmallInteger)  # 1 = equipe 1, e assim por diante
    score: Mapped[int]

    clear: Mapped["Clear"] = relationship(back_populates="nodes")


class ClearCharacter(Base):
    """Um personagem dentro de um clear, com seu cone de luz e posição na equipe."""

    __tablename__ = "clear_characters"
    __table_args__ = (
        CheckConstraint("eidolon BETWEEN 0 AND 6", name="ck_clear_characters_eidolon"),
        CheckConstraint("superimposition BETWEEN 1 AND 5", name="ck_clear_characters_superimposition"),
        CheckConstraint("side IN (1, 2, 3)", name="ck_clear_characters_side"),
        CheckConstraint("slot BETWEEN 1 AND 4", name="ck_clear_characters_slot"),
        # impede dois personagens na mesma posição da mesma equipe
        UniqueConstraint("clear_id", "side", "slot", name="uq_clear_characters_position"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    clear_id: Mapped[int] = mapped_column(ForeignKey("clears.id", ondelete="CASCADE"))
    character_id: Mapped[int] = mapped_column(ForeignKey("characters.id"))
    light_cone_id: Mapped[int | None] = mapped_column(ForeignKey("light_cones.id"))
    eidolon: Mapped[int] = mapped_column(SmallInteger, default=0)
    superimposition: Mapped[int] = mapped_column(SmallInteger, default=1)
    side: Mapped[int] = mapped_column(SmallInteger)
    slot: Mapped[int] = mapped_column(SmallInteger)

    clear: Mapped["Clear"] = relationship(back_populates="characters")
    character: Mapped["Character"] = relationship()
    light_cone: Mapped["LightCone | None"] = relationship()
    relics: Mapped[list["ClearCharacterRelic"]] = relationship(
        back_populates="clear_character", cascade="all, delete-orphan"
    )


class ClearCharacterRelic(Base):
    __tablename__ = "clear_character_relics"
    __table_args__ = (CheckConstraint("pieces IN (2, 4)", name="ck_clear_character_relics_pieces"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    clear_character_id: Mapped[int] = mapped_column(
        ForeignKey("clear_characters.id", ondelete="CASCADE")
    )
    relic_set_id: Mapped[int] = mapped_column(ForeignKey("relic_sets.id"))
    pieces: Mapped[int] = mapped_column(SmallInteger)

    clear_character: Mapped["ClearCharacter"] = relationship(back_populates="relics")
    relic_set: Mapped["RelicSet"] = relationship()
