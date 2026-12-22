import os
import runpy
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from check_class_policy import class_diagnostics

SCRIPT = Path(__file__).resolve().with_name("check_type_policy.py")
type_diagnostics = runpy.run_path(str(SCRIPT))["type_diagnostics"]
CLASS_SCRIPT = SCRIPT.with_name("check_class_policy.py")


HTTP_FIXTURE = (
    "from fastapi import APIRouter, Query, Request\n"
    "from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse\n"
    "from pydantic import BaseModel\n"
    "\n"
    "router = APIRouter()\n"
    "\n"
    "class Product(BaseModel):\n"
    "    article: str\n"
    "\n"
    "class ProductQuery(BaseModel):\n"
    '    article: str = ""\n'
    "\n"
)
HTTP_ROUTES = "app/routes.py"
HTTP_GIT_FIXTURE = HTTP_FIXTURE + "from fastapi import Response\n\n"
HTTP_LOAD = (
    '@router.get("/item", response_model=None)\n'
    "def load(request: Request) -> Product | Response:\n"
    '    article = request.query_params.get("article", "A")\n'
    "    return Product(article=article)\n"
)
HTTP_NEIGHBOR = (
    '@router.get("/neighbor", response_model=None)\n'
    "def neighbor(request: Request) -> Product | Response:\n"
    '    article = request.query_params.get("article", "N")\n'
    "    return Product(article=article)\n"
)


class HttpCase(NamedTuple):
    name: str
    source: str
    expected: tuple[tuple[str, str], ...] = ()
    module: tuple[str, str] | None = None
    remove_query_model: tuple[tuple[str, str], ...] = ()


class TypeDiagnosticsTests(unittest.TestCase):
    # Тест-кейс: Запрещённые типы в полях класса
    # allureid: 8c31c338-e139-4c30-9f42-945065384ef3
    def test_class_fields_reject_signature_types(self) -> None:
        """Тест-кейс: Поля используют запрещённые в сигнатуре типы.

        Ожидается TP010 с именами типов только на запрещённых полях.
        """
        # Given
        source = (
            "from collections.abc import Mapping\n"
            "from pydantic import JsonValue\n"
            "from typing import Any\n"
            "type Broad = list[Mapping[str, Any | object]]\n"
            "class Record:\n"
            "    count: int\n"
            "class Payload:\n"
            "    values: dict[str, JsonValue]\n"
            "    counts: dict[str, int]\n"
            "    nested: Broad\n"
            "    record: Record\n"
            "    def read(self) -> None:\n"
            "        local: dict[str, JsonValue] = {}\n"
        )
        # When
        result = sorted(class_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            [(line, message) for line, _, message in result],
            [
                (8, "TP010 forbidden types on field 'values' (JsonValue, dict)"),
                (9, "TP010 forbidden types on field 'counts' (dict)"),
                (10, "TP010 forbidden types on field 'nested' (Any, Mapping, object)"),
            ],
        )

    # Тест-кейс: Наследование от запрещённых контейнеров
    # allureid: f4dd6a23-851a-489c-84b4-6e9a8ba082e9
    def test_class_policy_rejects_forbidden_bases(self) -> None:
        """Тест-кейс: Заголовки используют прямые и косвенные запрещённые базы.

        Ожидается TP007 только на наследниках запрещённых контейнеров.
        """
        # Given
        source = (
            "from collections.abc import Mapping as ReadOnly, MutableMapping\n"
            "from typing import NamedTuple\n"
            "class Dictionary(dict): pass\n"
            "class Mapped(ReadOnly[str, int]): pass\n"
            "class Writable(MutableMapping[str, int]): pass\n"
            "TupleBase = tuple[int, int]\n"
            "class Positional(TupleBase): pass\n"
            "class Indirect(Positional): pass\n"
            "class Point(NamedTuple):\n"
            "    x: int\n"
            "def outer() -> None:\n"
            "    class dict: pass\n"
            "    class Custom(dict): pass\n"
        )
        # When
        result = sorted(class_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            [(line, message.split()[0]) for line, _, message in result],
            [(line, "TP007") for line in (3, 4, 5, 7, 8)],
        )

    # Тест-кейс: Недельный отчёт возвращается словарём под аннотацией Protocol
    # allureid: 05a1067d-efa0-4f2a-a061-77707a31454f
    def test_dictionary_literal_returned_as_protocol(self) -> None:
        """Тест-кейс: Словарь возвращается под аннотацией Protocol.

        Ожидается TP008 на литерале словаря.
        """
        # Given
        source = (
            "from typing import Literal, Protocol\n"
            "class WeeklyAdvertisingPayload(Protocol):\n"
            '    def get(self, key: Literal["period_to"], default: str | None = None, /) -> str | None: ...\n'
            "class WeeklyAdvertisingHistory:\n"
            "    def as_legacy(self) -> WeeklyAdvertisingPayload:\n"
            '        return {"period_to": "2026-12-21"}\n'
        )
        # When
        result = list(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [(6, 15, "TP008 return a named DTO instead of a dictionary as a Protocol")])

    # Тест-кейс: Словарный результат с псевдонимом протокола и условным возвратом
    # allureid: b5c8965c-996e-4b1e-a1df-a4f679a47eb6
    def test_dictionary_construction_in_aliased_protocol_returns(self) -> None:
        """Тест-кейс: Результат с псевдонимом протокола и условным возвратом.

        Ожидается TP008 для конструктора и словарного включения.
        """
        # Given
        source = (
            "from builtins import dict as make_dict\n"
            "from typing_extensions import Annotated, Protocol as Interface\n"
            "class Payload(Interface): pass\n"
            'type Result = Annotated[Payload | None, "result"]\n'
            'async def build(enabled: bool) -> "Result":\n'
            "    if enabled:\n"
            "        return make_dict(status=1)\n"
            "    return None if enabled else {key: key for key in range(1)}\n"
        )
        # When
        result = list(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (line, column, "TP008 return a named DTO instead of a dictionary as a Protocol")
                for line, column in ((7, 15), (8, 32))
            ],
        )

    # Тест-кейс: Именованный DTO, локальный словарь и поведенческий протокол
    # allureid: 8e0cad6f-aa14-4d6f-b226-9d15fd5c44a1
    def test_protocol_return_allows_dto_and_local_dictionary(self) -> None:
        """Тест-кейс: Функция использует словарь локально и возвращает DTO.

        Ожидается отсутствие диагностики, в том числе для локального имени dict.
        """
        # Given
        source = (
            "from dataclasses import dataclass\n"
            "from typing import Protocol\n"
            "class Reader(Protocol):\n"
            "    def read(self) -> int: ...\n"
            "@dataclass\n"
            "class Result:\n"
            "    count: int\n"
            "    def read(self) -> int: return self.count\n"
            "def create() -> Reader:\n"
            '    values = {"count": 1}\n'
            "    def dict() -> Result:\n"
            '        return Result(values["count"])\n'
            "    return dict()\n"
        )
        # When
        result = list(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [])

    # Тест-кейс: Наследование от встроенного словаря
    def test_dict_inheritance_diagnostics(self) -> None:
        """Тест-кейс: Наследование от встроенного словаря.

        Ожидается TP007 на каждом объявлении, которое наследуется от dict.
        """
        # Given
        source = (
            "import builtins as b\n"
            "import typing as t\n"
            "from builtins import dict as Dictionary\n"
            "Alias = Dictionary[str, int]\n"
            "class Direct(dict): pass\n"
            "class Qualified(b.dict): pass\n"
            "class Parameterized(dict[str, int]): pass\n"
            "class Typing(t.Dict[str, int]): pass\n"
            "class Mixin: pass\n"
            "class Multiple(Mixin, Alias): pass\n"
            "class Indirect(Multiple): pass\n"
        )
        # When
        result = list(class_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (line, 0, "TP007 classes must not inherit from dict, Mapping, MutableMapping or tuple")
                for line in (5, 6, 7, 8, 10, 11)
            ],
        )

    # Тест-кейс: Допустимое использование словарей и других баз
    def test_dict_inheritance_allows_dictionary_values_and_other_bases(self) -> None:
        """Тест-кейс: Допустимое использование словарей и других баз.

        Ожидается отсутствие диагностики для классов без словарной базы.
        """
        # Given
        source = (
            "from dataclasses import dataclass\n"
            "from pydantic import BaseModel\n"
            "from typing import TypedDict\n"
            "class Box[T]: pass\n"
            "Alias = Box[dict]\n"
            "class Child(Alias): pass\n"
            "class Row(Box[int]): pass\n"
            "class Compact(TypedDict):\n"
            "    count: int\n"
            "@dataclass\n"
            "class Record:\n"
            "    values: list[int]\n"
            "class Payload(BaseModel):\n"
            "    values: list[int]\n"
            "def outer() -> None:\n"
            "    values = dict(x=1)\n"
            "    class dict: pass\n"
            "    class Custom(dict): pass\n"
        )
        # When
        result = list(class_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [])

    # Тест-кейс: Отбор изменённых объявлений классов
    def test_dict_inheritance_selection_checks_declarations(self) -> None:
        """Тест-кейс: Отбор изменённых объявлений классов.

        Ожидается TP007 для новых и изменённых заголовков с запрещённой базой.
        """
        # Given
        previous = (
            "class Mixin: pass\n"
            "class Renamed(dict): pass\n"
            "class Inline(dict): tag = 1\n"
            "class Multiline(\n"
            "    dict,\n"
            "    Mixin,\n"
            "):\n"
            "    pass\n"
        )
        source = (
            previous.replace("Renamed", "Updated").replace("tag = 1", "tag = 2").replace("    Mixin,\n", "")
            + "class Added(dict): pass\n"
        )
        # When
        result = list(class_diagnostics(Path("sample.py"), source.encode(), previous=previous.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (line, 0, "TP007 classes must not inherit from dict, Mapping, MutableMapping or tuple")
                for line in (2, 4, 8)
            ],
        )

    # Тест-кейс: Модели на базе словаря, отображения и кортежа в сигнатурах
    # allureid: 8254c9d2-da61-4f04-a0e4-6bab74a76a72
    def test_signature_rejects_models_inheriting_from_containers(self) -> None:
        """Тест-кейс: Параметры и результаты используют наследников контейнеров.

        Ожидается TP009 для всех таких аннотаций.
        """
        # Given
        source = (
            "from collections.abc import Mapping as ReadOnly\n"
            "import typing as t\n"
            "class Mapped(ReadOnly[str, int]): pass\n"
            "class Writable(t.MutableMapping[str, int]): pass\n"
            "TupleBase = t.Tuple[int, int]\n"
            "class Positional(TupleBase): pass\n"
            "class Derived(Positional): pass\n"
            "class Dictionary(dict): pass\n"
            "type Result = list[Derived] | None\n"
            "def load(param: Mapped) -> Writable: ...\n"
            'def read() -> "Result": ...\n'
            "def save(value: Dictionary) -> None: ...\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            [(line, column, message.split()[0]) for line, column, message in result],
            [(10, 16, "TP009"), (10, 27, "TP009"), (11, 14, "TP009"), (12, 16, "TP009")],
        )

    # Тест-кейс: Именованный DTO с полем-кортежем и именованный кортеж
    # allureid: 050bdd4b-b885-49a5-9248-cfe0fe41e336
    def test_signature_allows_named_records_and_container_composition(self) -> None:
        """Тест-кейс: Именованные модели используют поля или композицию.

        Ожидается отсутствие диагностики для типизированного кортежа и NamedTuple.
        """
        # Given
        source = (
            "from collections.abc import Mapping\n"
            "from dataclasses import dataclass\n"
            "from typing import NamedTuple\n"
            "class InternalIndex(Mapping[str, int]): pass\n"
            "class Point(NamedTuple):\n"
            "    x: int\n"
            "@dataclass\n"
            "class Result:\n"
            "    index: InternalIndex\n"
            "    points: tuple[Point, ...]\n"
            "def build(points: tuple[Point, ...]) -> Result: ...\n"
        )
        # When
        result = list(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [])

    # Тест-кейс: Строковые и непараметризованные коллекции в сигнатуре
    # allureid: 34ee6633-9e42-4d71-9fe0-4173c44fe2f2
    def test_untyped_collections(self) -> None:
        """Тест-кейс: Строковые и непараметризованные коллекции в сигнатуре.

        Ожидается TP006 для входных и выходных аннотаций, включая вложенные типы.
        """
        # Given
        source = (
            "from collections.abc import Sequence as Seq\n"
            "from typing import Annotated, Optional, Tuple\n"
            "type Text = str\n"
            "type Stores = Tuple[Text, ...]\n"
            'def read(x: "Stores") -> list[Seq[Optional[Text]]]: ...\n'
            'def other(x: Annotated[frozenset[str], "tag"], y: set) -> tuple[str, int]: ...\n'
            "def bare(x: Seq) -> list[tuple]: ...\n"
        )
        # When
        result = list(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (5, 12, "TP006 use a named element type in 'tuple' instead of 'str'"),
                (5, 25, "TP006 use a named element type in 'Sequence' instead of 'str'"),
                (6, 13, "TP006 use a named element type in 'frozenset' instead of 'str'"),
                (6, 50, "TP006 specify element types for 'set'"),
                (6, 58, "TP006 use a named element type in 'tuple' instead of 'str'"),
                (7, 12, "TP006 specify element types for 'Sequence'"),
                (7, 20, "TP006 specify element types for 'tuple'"),
            ],
        )

    # Тест-кейс: Предметные типы и типизированные коллекции в сигнатуре
    # allureid: 7b50fa52-161c-42e1-9033-f924e8db5841
    def test_typed_collections(self) -> None:
        """Тест-кейс: Предметные типы и типизированные коллекции в сигнатуре.

        Ожидается отсутствие ошибок для NewType, Literal, обычного текста и числовых коллекций.
        """
        # Given
        source = (
            "from collections.abc import Sequence\n"
            "from typing import Annotated, Literal, NewType\n"
            "StoreSlug = NewType('StoreSlug', str)\n"
            "class Box[T]: pass\n"
            'def read(stores: tuple[StoreSlug, ...], note: str) -> Sequence[Literal["str"]]: ...\n'
            "def typed(x: list[Box[str]], y: Annotated[list[int], list[str]]) -> tuple[()]: ...\n"
            "def local() -> None:\n"
            "    names: list[str] = []\n"
        )
        # When
        result = list(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [])

    # Тест-кейс: Строковые элементы обобщённого псевдонима коллекции
    # allureid: c3ca989f-da60-4892-a973-df1ce2f0f58e
    def test_generic_collection_alias(self) -> None:
        """Тест-кейс: Строковые элементы обобщённого псевдонима коллекции.

        Ожидается TP006 после подстановки строки, включая вложенный псевдоним.
        """
        # Given
        source = (
            "type Items[T] = tuple[T, ...]\n"
            "type Recursive[T] = list[T | Recursive[T]]\n"
            "def read(x: Items[str], y: Items[Items[str]]) -> Items[int]: ...\n"
            "def recursive(x: Recursive[str]) -> Recursive[int]: ...\n"
            "type Bounded[T: dict] = tuple[T, ...]\n"
            "def bounded(x: Bounded[int]) -> None: ...\n"
        )
        # When
        result = list(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (3, 12, "TP006 use a named element type in 'tuple' instead of 'str'"),
                (3, 27, "TP006 use a named element type in 'tuple' instead of 'str'"),
                (4, 17, "TP006 use a named element type in 'list' instead of 'str'"),
                (6, 15, "TP002 forbidden type 'dict'"),
            ],
        )

    # Тест-кейс: Аналоги словаря в сигнатуре
    # allureid: 9dd6a318-d520-4ac6-9b78-0afd4a61a75f
    def test_mapping_variants(self) -> None:
        """Тест-кейс: Аналоги словаря в сигнатуре.

        Ожидается TP002 для map, словарных реализаций и TypedDict.
        """
        # Given
        source = (
            "from builtins import map as Map\n"
            "from collections import ChainMap, Counter, UserDict\n"
            "from types import MappingProxyType\n"
            "from typing import DefaultDict, OrderedDict, TypedDict as TD\n"
            "class Payload(TD):\n"
            "    slug: str\n"
            "class Child(Payload): pass\n"
            "Record = TD('Record', {'slug': str})\n"
            "def f(\n"
            "    a: dict[str, ...], b: Map, c: ChainMap[str, int], d: Counter[str],\n"
            "    e: UserDict[str, int], f: MappingProxyType[str, int],\n"
            "    g: DefaultDict[str, int], h: OrderedDict[str, int],\n"
            ") -> list[Child | Record]: ...\n"
        )
        # When
        result = list(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        forbidden = [message for _, _, message in result]
        self.assertEqual(
            forbidden,
            [
                f"TP002 forbidden type '{name}'"
                for name in (
                    "dict",
                    "map",
                    "ChainMap",
                    "Counter",
                    "UserDict",
                    "MappingProxyType",
                    "defaultdict",
                    "OrderedDict",
                    "TypedDict",
                )
            ],
        )

    # Тест-кейс: Тип результата при полностью аннотированных параметрах
    # allureid: 069b595c-3b5f-42af-bafd-0133f92f76af
    def test_valid_parameters(self) -> None:
        """Тест-кейс: Тип результата при полностью аннотированных параметрах.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = (
            "class StockRow:\n"
            "    count: int\n"
            "\n"
            "def copy(src: list[StockRow], limit: int | None = None):\n"
            "    return src[:limit]\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [(4, 0, "TP001 missing return type for function 'copy'")])

    # Тест-кейс: Пропуски в сигнатуре функции
    # allureid: 3a144533-20f2-4341-935c-9dd6d9bbfe3b
    def test_missing_parameters(self) -> None:
        """Тест-кейс: Пропуски в сигнатуре функции.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = "def f(a, /, b=1, *args, ok: int, flag=False, **kwargs): pass\n"
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (1, 0, "TP001 missing return type for function 'f'"),
                (1, 6, "TP001 missing type for parameter 'a'"),
                (1, 12, "TP001 missing type for parameter 'b'"),
                (1, 18, "TP001 missing type for parameter 'args'"),
                (1, 33, "TP001 missing type for parameter 'flag'"),
                (1, 47, "TP001 missing type for parameter 'kwargs'"),
            ],
        )

    # Тест-кейс: Вложенная асинхронная функция
    # allureid: 1124438a-3560-4872-abb6-be3253c69c02
    def test_nested_async(self) -> None:
        """Тест-кейс: Вложенная асинхронная функция.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = (
            "class C:\n    def outer(receiver, /, n: int) -> None:\n        async def inner(self): pass\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (3, 8, "TP001 missing return type for function 'inner'"),
                (3, 24, "TP001 missing type for parameter 'self'"),
            ],
        )

    # Тест-кейс: Граница исключения для методов
    # allureid: 9168ec02-de91-4a60-84c9-a3f73eb4bab0
    def test_method_receivers(self) -> None:
        """Тест-кейс: Граница исключения для методов.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = (
            "class C:\n"
            "    @classmethod\n"
            "    def load(cls, key): pass\n"
            "    @staticmethod\n"
            "    def parse(cls, key: str): pass\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (3, 4, "TP001 missing return type for function 'load'"),
                (3, 18, "TP001 missing type for parameter 'key'"),
                (5, 4, "TP001 missing return type for function 'parse'"),
                (5, 14, "TP001 missing type for parameter 'cls'"),
            ],
        )

    # Тест-кейс: Запрещённая аннотация получателя
    # allureid: f1392d52-31c3-4635-8e51-ae6ac0c45fef
    def test_annotated_receiver(self) -> None:
        """Тест-кейс: Запрещённая аннотация получателя.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = "class C:\n    def read(self: Any) -> None: pass\n"
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [(2, 19, "TP002 forbidden type 'Any'")])

    # Тест-кейс: Вложенные типы и повторы
    # allureid: 93b797e6-1378-4ad8-b719-93d8577eb057
    def test_nested_duplicates(self) -> None:
        """Тест-кейс: Вложенные типы и повторы.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = (
            "import typing as t\n"
            "from typing_extensions import Any as A\n"
            'def f(x: "list[t.Dict[str, A]]") -> tuple[dict, A, dict, A]: pass\n'
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (3, 9, "TP002 forbidden type 'Any'"),
                (3, 9, "TP002 forbidden type 'dict'"),
                (3, 36, "TP002 forbidden type 'Any'"),
                (3, 36, "TP002 forbidden type 'dict'"),
            ],
        )

    # Тест-кейс: Значения Literal и метаданные Annotated
    # allureid: 0f0532c2-b441-4285-8916-0a65c58f6c08
    def test_literal_metadata(self) -> None:
        """Тест-кейс: Значения Literal и метаданные Annotated.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = (
            "from typing import Annotated, Literal\n"
            "\n"
            'def f(x: Literal["Any", "dict"], y: Annotated[str, "dict"], z: Annotated[dict, "Any"]) -> None: ...\n'
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [(3, 63, "TP002 forbidden type 'dict'")])
        aliased = (
            "from typing import Annotated, Literal\n"
            "L = Literal\n"
            "A = Annotated\n"
            'def f(x: L["Any"], y: A[str, dict[str, object]]) -> None: ...\n'
        )
        self.assertEqual(list(type_diagnostics(Path("sample.py"), aliased.encode())), [])

    # Тест-кейс: Словарные поля без конкретных типов
    # allureid: 4e1725b6-7421-4f2a-8fae-1b7e55f0f93a
    def test_dto_fields_reject_opaque_mappings(self) -> None:
        """Тест-кейс: Поля DTO скрывают состав данных в словарях.

        Ожидается TP010 для нетипизированных словарей, вложенного dict и TypedDict.
        """
        # Given
        source = (
            "from collections.abc import Mapping\n"
            "from dataclasses import dataclass\n"
            "from typing import Annotated, Any, TypedDict\n"
            "type Raw = dict\n"
            "class Legacy(TypedDict):\n"
            "    count: int\n"
            "@dataclass(frozen=True, slots=True)\n"
            "class CalculationSources:\n"
            "    prices: dict[str, dict]\n"
            "    buyout_settings: dict\n"
            "    by_key: dict[tuple[str, str], Raw]\n"
            '    row: Annotated[Mapping | None, "snapshot"]\n'
            "    demand: list[Legacy]\n"
            "    cache: dict[str, Any]\n"
            "    data: dict[str, object]\n"
        )
        # When
        result = sorted(class_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            [(line, message.split()[0]) for line, _, message in result],
            [(line, "TP010") for line in range(9, 16)],
        )

    # Тест-кейс: Строки БД передаются за пределы адаптера
    # allureid: ec8db8e4-c644-4250-9356-96faf424cd12
    def test_database_rows_are_rejected_in_returns_and_fields(self) -> None:
        """Тест-кейс: Сырая строка БД используется как результат или поле.

        Ожидается TP011 для обоих случаев, включая алиасы драйверов.
        """
        # Given
        source = (
            "from asyncpg import Record\n"
            "from dataclasses import dataclass\n"
            "from sqlalchemy.engine import RowMapping as SqlRow\n"
            "from sqlite3 import Row as SqliteRow\n"
            "type Rows = list[SqlRow]\n"
            "@dataclass\n"
            "class Payload:\n"
            "    source: Record\n"
            "def load() -> Rows: ...\n"
            "def read() -> SqliteRow | None: ...\n"
        )
        # When
        result = sorted(
            (
                *type_diagnostics(Path("sample.py"), source.encode()),
                *class_diagnostics(Path("sample.py"), source.encode()),
            )
        )
        # Then
        self.assertEqual(
            [(line, message.split()[0]) for line, _, message in result],
            [(8, "TP011"), (9, "TP011"), (10, "TP011")],
        )

    # Тест-кейс: Адаптер преобразует строку БД в именованный DTO
    # allureid: ccb0e4cc-5c49-4aff-ae6b-6c4123b868b8
    def test_database_row_is_allowed_as_mapper_input(self) -> None:
        """Тест-кейс: Адаптер принимает сырую строку и возвращает DTO.

        Ожидается отсутствие диагностики для строки на входе и типизированного индекса DTO.
        """
        # Given
        source = (
            "from dataclasses import dataclass\n"
            "from sqlite3 import Row\n"
            "from typing import ClassVar\n"
            "@dataclass\n"
            "class Item:\n"
            "    count: int\n"
            "@dataclass\n"
            "class Inventory:\n"
            "    settings: ClassVar[dict] = {}\n"
            "    by_key: dict[tuple[str, str], Item]\n"
            "def _to_item(row: Row) -> Item:\n"
            '    return Item(count=int(row["count"]))\n'
        )
        # When
        result = list(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [])

    # Тест-кейс: Поле DTO и локальная переменная
    # allureid: 217a8827-52aa-4e71-9b26-67c7e0565cd4
    def test_fields_and_locals(self) -> None:
        """Тест-кейс: Поле DTO и локальная переменная.

        Ожидается отсутствие диагностик.
        """
        # Given
        source = (
            "from collections.abc import Mapping, MutableMapping\n"
            "from pydantic import BaseModel, JsonValue\n"
            "from typing import Any\n"
            "\n"
            "class Payload(BaseModel):\n"
            "    raw: tuple[dict[str, int], Mapping[str, int], MutableMapping[str, int], Any, object, JsonValue]\n"
            "\n"
            "    def read(self) -> None:\n"
            "        local: tuple[dict[str, int], Mapping[str, int], MutableMapping[str, int], Any, object, JsonValue]\n"
            "        index: dict[str, int] = dict()\n"
            "        snapshot = self.model_dump()\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [])

    # Тест-кейс: Цепочка псевдонимов в сигнатуре
    # allureid: 1ad27411-99f4-4e67-8db9-0e441b77a9a1
    def test_aliases(self) -> None:
        """Тест-кейс: Цепочка псевдонимов в сигнатуре.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = "Raw = dict[str, int]\nAlias = Raw\nfield: Alias\n\ndef load(data: Alias) -> None: ...\n"
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [(5, 15, "TP002 forbidden type 'dict'")])

    # Тест-кейс: Циклический псевдоним в сигнатуре
    # allureid: 05b06588-dd6e-44dc-a801-7e753fb45105
    def test_cyclic_alias(self) -> None:
        """Тест-кейс: Циклический псевдоним в сигнатуре.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = "from typing import Any\n\nA = B\nB = A | Any\n\ndef f(x: A) -> None: ...\n"
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [(6, 9, "TP002 forbidden type 'Any'")])

    # Тест-кейс: Неиспользуемые объявления псевдонимов
    # allureid: 8b9e5958-e23a-4363-9320-12d17fbf3c53
    def test_type_alias_declarations(self) -> None:
        """Тест-кейс: Неиспользуемые объявления псевдонимов.

        Ожидается отсутствие диагностик.
        """
        # Given
        source = (
            "from typing import Any, TypeAlias\n"
            "\n"
            "Old: TypeAlias = dict[str, int]\n"
            "type New = list[Any]\n"
            "\n"
            "def f(value: int) -> int: return value\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [])

    # Тест-кейс: Ограничение и значение по умолчанию параметра типа
    # allureid: f129af25-421e-4069-b4a5-e5832e743788
    def test_type_parameter(self) -> None:
        """Тест-кейс: Ограничение и значение по умолчанию параметра типа.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = (
            "from typing import Any, TypeVar\n"
            "\n"
            "Legacy = TypeVar('Legacy', bound=dict, default=Any)\n"
            "\n"
            "def f[T: dict = Any](x: T) -> T: ...\n"
            "def g(x: Legacy) -> Legacy: ...\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (5, 24, "TP002 forbidden type 'Any'"),
                (5, 24, "TP002 forbidden type 'dict'"),
                (5, 30, "TP002 forbidden type 'Any'"),
                (5, 30, "TP002 forbidden type 'dict'"),
                (6, 9, "TP002 forbidden type 'Any'"),
                (6, 9, "TP002 forbidden type 'dict'"),
                (6, 20, "TP002 forbidden type 'Any'"),
                (6, 20, "TP002 forbidden type 'dict'"),
            ],
        )

    # Тест-кейс: Неразбираемая строка внутри аннотации
    # allureid: 343e5eb2-e99b-4db9-9e7a-834f3eaf4ccc
    def test_invalid_forward_reference(self) -> None:
        """Тест-кейс: Неразбираемая строка внутри аннотации.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = 'from typing import Any\n\ndef f(x: "list[", y: Any) -> None: ...\n'
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [(3, 21, "TP002 forbidden type 'Any'")])

    # Тест-кейс: TP002 для вложенного dict и JsonValue
    # allureid: 95e6482e-08e1-4838-a2d0-bc4653b06768
    def test_json_dict(self) -> None:
        """Тест-кейс: TP002 для вложенного dict и JsonValue.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = (
            "from pydantic import JsonValue\n"
            "from typing import Any\n"
            "\n"
            "def f(\n"
            "    rows: list[dict[str, int]],\n"
            "    mixed: tuple[dict[str, JsonValue], dict[str, JsonValue], Any],\n"
            ") -> list[dict[str, int]]: ...\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (5, 10, "TP002 forbidden type 'dict'"),
                (6, 11, "TP002 forbidden type 'Any'"),
                (6, 11, "TP002 forbidden type 'JsonValue'"),
                (6, 11, "TP002 forbidden type 'dict'"),
                (7, 5, "TP002 forbidden type 'dict'"),
            ],
        )

    # Тест-кейс: Квалифицированные и импортированные имена в сигнатуре
    # allureid: 30e19e08-c9db-4042-937f-c6d2dbedc176
    def test_qualified_mappings(self) -> None:
        """Тест-кейс: Квалифицированные и импортированные имена в сигнатуре.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = (
            "import collections.abc as abc\n"
            "import pydantic\n"
            "import typing\n"
            "from pydantic import JsonValue as J\n"
            "from typing import Dict as D\n"
            "\n"
            "class StockRow:\n"
            "    count: int\n"
            "\n"
            "def typed(data: D[str, int]) -> D[str, int]: ...\n"
            "def read(data: typing.Mapping[str, StockRow]) -> typing.Mapping[str, StockRow]: ...\n"
            "def write(data: list[abc.MutableMapping[str, str]]) -> list[abc.MutableMapping[str, str]]: ...\n"
            "def payload(data: typing.Mapping[str, J]) -> abc.MutableMapping[str, pydantic.JsonValue]: ...\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (10, 16, "TP002 forbidden type 'dict'"),
                (10, 32, "TP002 forbidden type 'dict'"),
                (11, 15, "TP002 forbidden type 'Mapping'"),
                (11, 49, "TP002 forbidden type 'Mapping'"),
                (12, 16, "TP002 forbidden type 'MutableMapping'"),
                (12, 55, "TP002 forbidden type 'MutableMapping'"),
                (13, 18, "TP002 forbidden type 'JsonValue'"),
                (13, 18, "TP002 forbidden type 'Mapping'"),
                (13, 45, "TP002 forbidden type 'JsonValue'"),
                (13, 45, "TP002 forbidden type 'MutableMapping'"),
            ],
        )

    # Тест-кейс: object в сигнатуре валидатора
    # allureid: d2969808-f259-41b6-acfa-86297f5f9057
    def test_object_values(self) -> None:
        """Тест-кейс: object в сигнатуре валидатора.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = (
            "import builtins\n"
            "from collections.abc import Mapping\n"
            "from pydantic import BaseModel, field_validator\n"
            "\n"
            "class Query(BaseModel):\n"
            "    value: int\n"
            "\n"
            '    @field_validator("value", mode="before")\n'
            "    @classmethod\n"
            "    def parse(cls, raw: object) -> builtins.object: return raw\n"
            "\n"
            "def f(data: Mapping[int, object]) -> int: return len(data)\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (10, 24, "TP002 forbidden type 'object'"),
                (10, 35, "TP002 forbidden type 'object'"),
                (12, 12, "TP002 forbidden type 'Mapping'"),
                (12, 12, "TP002 forbidden type 'object'"),
            ],
        )

    # Тест-кейс: Вложенная async def со строковой аннотацией и обёртками
    # allureid: 99c6583a-e042-4355-a0e0-8c194828e606
    def test_wrapped_values(self) -> None:
        """Тест-кейс: Вложенная async def со строковой аннотацией и обёртками.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = (
            "from collections.abc import Mapping\n"
            "from pydantic import JsonValue\n"
            "from typing import Annotated, Optional, Union\n"
            "\n"
            "def outer() -> None:\n"
            "    async def inner(\n"
            '        q: "list[Optional[Mapping[str, JsonValue]]]",\n'
            "        u: tuple[Union[Mapping[str, JsonValue], None]],\n"
            '        a: Annotated[Mapping[str, JsonValue | None] | None, "meta"],\n'
            "    ) -> JsonValue | None: ...\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (7, 11, "TP002 forbidden type 'JsonValue'"),
                (7, 11, "TP002 forbidden type 'Mapping'"),
                (8, 11, "TP002 forbidden type 'JsonValue'"),
                (8, 11, "TP002 forbidden type 'Mapping'"),
                (9, 11, "TP002 forbidden type 'JsonValue'"),
                (9, 11, "TP002 forbidden type 'Mapping'"),
                (10, 9, "TP002 forbidden type 'JsonValue'"),
            ],
        )

    # Тест-кейс: Объявления и цепочки локальных псевдонимов JSON
    # allureid: 2668153b-4782-4381-9d91-d26eb1df65c4
    def test_declared_aliases(self) -> None:
        """Тест-кейс: Объявления и цепочки локальных псевдонимов JSON.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = (
            "from collections.abc import Mapping\n"
            "from pydantic import JsonValue\n"
            "from typing import TypeAlias\n"
            "\n"
            "Base = Mapping[str, JsonValue]\n"
            "Intermediate = Base\n"
            "Legacy: TypeAlias = Intermediate\n"
            "type Modern = Base\n"
            "\n"
            "class Report:\n"
            "    rows: list[Legacy]\n"
            "\n"
            "def f(row: Modern) -> Intermediate: ...\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (13, 11, "TP002 forbidden type 'JsonValue'"),
                (13, 11, "TP002 forbidden type 'Mapping'"),
                (13, 22, "TP002 forbidden type 'JsonValue'"),
                (13, 22, "TP002 forbidden type 'Mapping'"),
            ],
        )

    # Тест-кейс: Рекурсивный псевдоним открытого JSON
    # allureid: 777d50da-8df3-4471-a2d2-041ad48ae0d4
    def test_recursive_json(self) -> None:
        """Тест-кейс: Рекурсивный псевдоним открытого JSON.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = (
            "from collections.abc import Mapping\n"
            "from dataclasses import dataclass\n"
            "\n"
            'Recursive = None | bool | int | float | str | list["Recursive"] | Mapping[str, "Recursive"]\n'
            "\n"
            "@dataclass\n"
            "class ConcreteDto:\n"
            "    name: str\n"
            "\n"
            "Finite = str | int | ConcreteDto\n"
            "\n"
            "def f(bad: Recursive, good: Finite) -> Finite: ...\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [(12, 11, "TP002 forbidden type 'Mapping'")])

    # Тест-кейс: Отображения в ограничении и значении по умолчанию параметра типа
    # allureid: 3ace7d1a-04d5-4348-9dd9-3b61c7d17fe2
    def test_mapping_type_parameter(self) -> None:
        """Тест-кейс: Отображения в ограничении и значении по умолчанию параметра типа.

        Ожидается точный список диагностик с координатами.
        """
        # Given
        source = (
            "from collections.abc import Mapping, MutableMapping\n"
            "from pydantic import JsonValue\n"
            "\n"
            "def f[T: Mapping[str, JsonValue] = MutableMapping[str, object]](value: list[T]) -> None: ...\n"
            "def g[T: Mapping[str, JsonValue] = MutableMapping[str, object]](value: int) -> int: ...\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(
            result,
            [
                (4, 71, "TP002 forbidden type 'JsonValue'"),
                (4, 71, "TP002 forbidden type 'Mapping'"),
                (4, 71, "TP002 forbidden type 'MutableMapping'"),
                (4, 71, "TP002 forbidden type 'object'"),
            ],
        )

    # Тест-кейс: Типы в аргументах Pydantic TypeAdapter
    # allureid: c5fbba1a-7040-4d09-86de-9fb0d0b61b8d
    def test_adapter_arguments(self) -> None:
        """Тест-кейс: Типы в аргументах Pydantic TypeAdapter.

        Ожидается отсутствие диагностик.
        """
        # Given
        source = (
            "import pydantic\n"
            "from collections.abc import Mapping, MutableMapping\n"
            "from pydantic import JsonValue, TypeAdapter as Adapter\n"
            "from typing import Any\n"
            "\n"
            "Argument = tuple[Mapping[str, JsonValue], MutableMapping[str, object], Any]\n"
            "direct = pydantic.TypeAdapter(dict[str, pydantic.JsonValue])\n"
            "\n"
            "def make() -> None:\n"
            "    nested = Adapter(Argument)\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [])

    # Тест-кейс: DTO и именованный предметный контейнер в сигнатурах
    # allureid: 898e07bf-e7e0-4a54-9679-c04840121792
    def test_concrete_dtos(self) -> None:
        """Тест-кейс: DTO и именованный предметный контейнер в сигнатурах.

        Ожидается отсутствие диагностик.
        """
        # Given
        source = (
            "from collections.abc import Mapping, MutableMapping\n"
            "from dataclasses import dataclass\n"
            "from pydantic import BaseModel, TypeAdapter\n"
            "\n"
            "class StockRow(BaseModel):\n"
            "    amount: int\n"
            "\n"
            "@dataclass\n"
            "class StockIndex:\n"
            "    rows: Mapping[str, StockRow]\n"
            "    pending: MutableMapping[str, StockRow | None]\n"
            "\n"
            "def collect(rows: list[StockRow], index: StockIndex) -> list[StockRow]: return rows\n"
            "def keep(row: StockRow, index: StockIndex) -> StockIndex: return index\n"
            "\n"
            "index_adapter = TypeAdapter(dict[str, StockRow])\n"
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [])

    # Тест-кейс: Запрещённые имена как данные и обычные выражения
    # allureid: 8a2f6079-c387-4c44-bafe-e35bd824ca3e
    def test_non_type_expressions(self) -> None:
        """Тест-кейс: Запрещённые имена как данные и обычные выражения.

        Ожидается отсутствие диагностик.
        """
        # Given
        source = (
            "from typing import Annotated, Literal\n"
            "from pydantic import JsonValue\n"
            "\n"
            "def show(\n"
            '    x: Literal["Mapping[str, JsonValue]", "dict[str, object]"],\n'
            '    y: Annotated[str, "Mapping[str, JsonValue]", dict[str, object]],\n'
            ") -> str:\n"
            "    return y\n"
            "\n"
            'text = {"example": "dict[str, JsonValue]"}\n'
            'runtime = show("Mapping[str, JsonValue]", str(dict[str, JsonValue]))\n'
        )
        # When
        result = sorted(type_diagnostics(Path("sample.py"), source.encode()))
        # Then
        self.assertEqual(result, [])


class TypePolicyCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env["GIT_CEILING_DIRECTORIES"] = str(self.directory.parent)
        self.env["GIT_CONFIG_COUNT"] = "1"
        self.env["GIT_CONFIG_KEY_0"] = "safe.directory"
        self.env["GIT_CONFIG_VALUE_0"] = self.directory.as_posix()
        self.env["PYTHONUTF8"] = "1"

    def write(self, name: str, source: str) -> None:
        path = self.directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source + "\n", encoding="utf-8")

    def git(self, *args: str, data: str | None = None) -> str:
        return subprocess.run(
            ["git", *args],
            cwd=self.directory,
            env=self.env,
            input=data.encode() if data else None,
            capture_output=True,
            check=True,
        ).stdout.decode("utf-8")

    def check_policy(self, *args: str, script: Path = SCRIPT) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", str(script), *args],
            cwd=self.directory,
            env=self.env,
            capture_output=True,
            encoding="utf-8",
        )

    def assert_clean(self, result: subprocess.CompletedProcess[str], count: int) -> None:
        self.assertEqual(result.stderr, "")
        lines = result.stdout.splitlines()
        self.assertEqual(result.returncode, 0, "\n".join(lines[:4] + lines[-3:]))
        self.assertEqual(result.stdout, f"0 type policy violations in {count} Python files.\n")

    # Тест-кейс: Новые поля в индексе и рабочей копии
    # allureid: 806a7f85-1fa4-4fd0-bb40-15071c9aa667
    def test_class_policy_uses_selected_git_snapshot(self) -> None:
        """Тест-кейс: Индекс и рабочая копия содержат разные объявления.

        Ожидается диагностика только в выбранном снимке и охвате.
        """
        # Given
        source = (
            "from pydantic import JsonValue\n"
            "class Payload(dict):\n"
            "    previous: dict\n"
            "    def read(self) -> int: return 1"
        )
        self.commit_sample(source)
        staged = source.replace("return 1", "return 2") + "\n    values: dict[str, JsonValue]"
        self.stage_sample(staged)
        self.write("app/sample.py", staged.replace("dict[str, JsonValue]", "int"))
        self.write("app/untracked.py", "class Fresh:\n    values: dict[str, int]")
        # When
        index_changes = self.check_policy("--changed-classes", script=CLASS_SCRIPT)
        disk_changes = self.check_policy("--changed-classes", "--worktree", script=CLASS_SCRIPT)
        full_index = self.check_policy("--index", script=CLASS_SCRIPT)
        # Then
        self.assert_diagnostics(
            index_changes, "app/sample.py:5:13: TP010 forbidden types on field 'values' (JsonValue, dict)"
        )
        self.assert_diagnostics(
            disk_changes, "app/untracked.py:2:13: TP010 forbidden types on field 'values' (dict)"
        )
        self.assert_diagnostics(
            full_index,
            "app/sample.py:2:1: TP007 classes must not inherit from dict, Mapping, MutableMapping or tuple",
            "app/sample.py:3:15: TP010 forbidden types on field 'previous' (dict)",
            "app/sample.py:5:13: TP010 forbidden types on field 'values' (JsonValue, dict)",
        )

    # Тест-кейс: Словарный результат под импортированным протоколом из индекса
    # allureid: 48f1d988-c843-4bbc-a986-d12101bfdafa
    def test_protocol_dictionary_return_uses_selected_git_snapshot(self) -> None:
        """Тест-кейс: Протокол результата загружается из выбранного снимка Git.

        Ожидается TP008 для изменённой функции в индексе и чистая рабочая копия.
        """
        # Given
        self.write("app/types.py", "from typing import Protocol\nclass Payload(Protocol): pass")
        source = "from app.types import Payload\ndef load() -> Payload:\n    raise NotImplementedError"
        self.commit_sample(source, "app/consumer.py")
        updated = source.replace("raise NotImplementedError", 'return {"count": 1}')
        self.stage_sample(updated, "app/consumer.py")
        self.write("app/types.py", "class Payload: pass")
        self.write("app/consumer.py", updated.replace('return {"count": 1}', "return Payload()"))
        # When
        indexed = self.check_policy("--changed-functions", "app/consumer.py")
        worktree = self.check_policy("--changed-functions", "--worktree", "app/consumer.py")
        # Then
        self.assert_diagnostics(
            indexed,
            "app/consumer.py:3:12: TP008 return a named DTO instead of a dictionary as a Protocol",
        )
        self.assert_clean(worktree, 1)

    # Тест-кейс: Хук проверяет изменённое поле при неизменном заголовке DTO
    # allureid: f297910c-13d4-47b6-aef5-583650c1b5d7
    def test_dto_field_policy_checks_only_changed_declarations(self) -> None:
        """Тест-кейс: Изменилось поле DTO, объявление класса осталось прежним.

        Ожидается TP010 для изменённого поля в индексе и рабочей копии.
        """
        # Given
        source = (
            "from dataclasses import dataclass\n"
            "@dataclass\n"
            "class CalculationSettings:\n"
            "    previous: dict\n"
            "    by_key: dict[tuple[str, str], int]"
        )
        self.commit_sample(source)
        self.stage_sample(source.replace("str], int]", "str], dict]"))
        # When
        worktree = self.check_policy("--changed-classes", "--worktree", script=CLASS_SCRIPT)
        index = self.check_policy("--changed-classes", script=CLASS_SCRIPT)
        # Then
        for result in (worktree, index):
            self.assert_diagnostics(
                result, "app/sample.py:5:13: TP010 forbidden types on field 'by_key' (dict)"
            )

    # Тест-кейс: Новая сигнатура использует импортированного наследника tuple
    # allureid: 77ade498-ced8-44e3-a48a-5df77cc6a689
    def test_signature_rejects_imported_tuple_subclass_from_unchanged_file(self) -> None:
        """Тест-кейс: В изменённой функции используется класс из другого файла.

        Ожидается TP009 для результата при проверке изменённых функций в индексе.
        """
        # Given
        self.write("app/types.py", "class Base(tuple): pass\nclass Payload(Base): pass")
        source = "from app.types import Payload\ndef load() -> None: ..."
        self.commit_sample(source, "app/consumer.py")
        self.stage_sample(source.replace("-> None", "-> Payload"), "app/consumer.py")
        # When
        result = self.check_policy("--changed-functions", "app/consumer.py")
        # Then
        self.assert_diagnostics(
            result,
            "app/consumer.py:2:15: TP009 models in function signatures must not inherit from "
            "dict, Mapping, MutableMapping or tuple",
        )

    # Тест-кейс: Наследование от словаря в выбранном снимке
    def test_dict_inheritance_resolves_the_selected_git_snapshot(self) -> None:
        """Тест-кейс: Наследование от словаря в выбранном снимке.

        Ожидается код 1 только при запрещённом наследовании в проверяемом снимке.
        """
        # Given
        source = "from app.types import Parent\nclass Payload(\n    object,\n):\n    pass"
        self.write("app/types.py", "Alias = dict[str, int]\nclass Parent(Alias): pass")
        self.commit_sample(source, "app/consumer.py")
        self.stage_sample(source.replace("    object,", "    Parent,"), "app/consumer.py")
        self.write("app/types.py", "class Parent: pass")
        # When
        flags = ("app/consumer.py",)
        worktree = self.check_policy(*flags, script=CLASS_SCRIPT)
        changed_worktree = self.check_policy("--changed-classes", "--worktree", *flags, script=CLASS_SCRIPT)
        index = self.check_policy("--index", *flags, script=CLASS_SCRIPT)
        changed_index = self.check_policy("--changed-classes", *flags, script=CLASS_SCRIPT)
        self.write("app/types.py", "class Parent(dict): pass")
        updated_worktree = self.check_policy("--changed-classes", "--worktree", *flags, script=CLASS_SCRIPT)
        # Then
        self.assert_clean(worktree, 1)
        self.assert_clean(changed_worktree, 1)
        for result in (index, changed_index, updated_worktree):
            self.assert_diagnostics(
                result,
                "app/consumer.py:2:1: TP007 classes must not inherit from dict, Mapping, MutableMapping or tuple",
            )

    # Тест-кейс: Изменение псевдонима при неизменном заголовке
    def test_dict_inheritance_audits_unchanged_headers_after_an_alias_edit(self) -> None:
        """Тест-кейс: Изменение псевдонима при неизменном заголовке.

        Ожидается TP007 при полном аудите и чистый результат проверки изменений.
        """
        # Given
        source = "Base = object\nclass Payload(Base): pass"
        self.commit_sample(source)
        self.stage_sample(source.replace("object", "dict"))
        # When
        worktree = self.check_policy(script=CLASS_SCRIPT)
        index = self.check_policy("--index", script=CLASS_SCRIPT)
        changed_index = self.check_policy("--changed-classes", script=CLASS_SCRIPT)
        # Then
        for result in (worktree, index):
            self.assert_diagnostics(
                result,
                "app/sample.py:2:1: TP007 classes must not inherit from dict, Mapping, MutableMapping or tuple",
            )
        self.assert_clean(changed_index, 1)

    # Тест-кейс: Рабочее дерево после исправлений
    # allureid: 5d81db22-8fa8-4877-a35b-8bbb067bd62e
    def test_working_tree(self) -> None:
        """Тест-кейс: Рабочее дерево после исправлений.

        Ожидается код 0 и сводка без нарушений по всем файлам рабочего дерева.
        """
        # Given
        for path in ("app/a.py", "scripts/b.py", "run.py", ".githooks/check_type_policy.py"):
            self.write(path, "def f() -> None: pass")
        self.write("tests/ignored.py", "def ignored(): pass")
        # When
        result = self.check_policy()
        # Then
        self.assert_clean(result, 4)

    # Тест-кейс: Полный снимок исправлений
    # allureid: 4536569f-6fcd-469e-a77c-869e156e05bf
    def test_complete_index(self) -> None:
        """Тест-кейс: Полный снимок исправлений.

        Ожидается код 0 и сводка по всем файлам отдельного индекса без изменения пользовательского индекса.
        """
        # Given
        self.git("init", "-q")
        self.write("app/a.py", "def f() -> None: pass")
        self.write(".githooks/check_type_policy.py", "def f() -> None: pass")
        self.git("add", ".")
        index = self.directory / ".git/index"
        before = index.read_bytes()
        self.write("app/a.py", "def f(): pass")
        self.write("app/untracked.py", "def f(): pass")
        # When
        result = self.check_policy("--index")
        # Then
        self.assertEqual(index.read_bytes(), before)
        self.assert_clean(result, 2)

    # Тест-кейс: Стандартные пути
    # allureid: a011ee92-474e-4c9e-a5b9-4e9f39a28e95
    def test_default_paths(self) -> None:
        """Тест-кейс: Стандартные пути.

        Ожидается код 1. В выводе только четыре стандартных пути в указанном порядке.
        """
        # Given
        for path in (
            ".githooks/check_type_policy.py",
            "app/sub/a.py",
            "scripts/b.py",
            "run.py",
            "tests/t.py",
            "app/x.txt",
            ".githooks/ignored.py",
        ):
            self.write(path, "def f(x) -> None: pass")
        # When
        result = self.check_policy()
        # Then
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(
            result.stdout,
            ".githooks/check_type_policy.py:1:7: TP001 missing type for parameter 'x'\napp/sub/a.py:1:7: TP001 missing type for parameter 'x'\nrun.py:1:7: TP001 missing type for parameter 'x'\nscripts/b.py:1:7: TP001 missing type for parameter 'x'\n4 type policy violations in 4 Python files.\n",
        )
        self.assertEqual(result.stderr, "")

    # Тест-кейс: Пересекающиеся явные пути
    # allureid: 5e302a81-6371-4965-8033-97e3fcb9f0fa
    def test_overlapping_paths(self) -> None:
        """Тест-кейс: Пересекающиеся явные пути.

        Ожидается код 1. Файл a.py учтён один раз. Стандартный run.py за пределами выборки.
        """
        # Given
        self.write("src/a.py", "def f(x: dict) -> None: pass")
        self.write("src/b.py", "x: int")
        self.write("run.py", "x: Any")
        # When
        result = self.check_policy("src/a.py", "src")
        # Then
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(
            result.stdout,
            "src/a.py:1:10: TP002 forbidden type 'dict'\n1 type policy violations in 2 Python files.\n",
        )
        self.assertEqual(result.stderr, "")

    # Тест-кейс: Отсутствующий файл
    # allureid: 66bfd5ec-794f-4f37-a47f-b4277d4f7b5c
    def test_missing_file(self) -> None:
        """Тест-кейс: Отсутствующий файл.

        Ожидается код 2. Нулевое число нарушений не означает успех при ошибке чтения.
        """
        # Given
        self.assertFalse((self.directory / "missing.py").exists())
        # When
        result = self.check_policy("missing.py")
        # Then
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "0 type policy violations in 1 Python files.\n")
        self.assertRegex(result.stderr, r"^missing\.py: .*Errno 2.*\n$")

    # Тест-кейс: Синтаксическая ошибка среди нарушений
    # allureid: fee970fd-6c48-4712-9c76-01b5ddb455ef
    def test_syntax_error(self) -> None:
        """Тест-кейс: Синтаксическая ошибка среди нарушений.

        Ожидается код 2. Обход продолжается. Код 2 имеет приоритет над кодом 1.
        """
        # Given
        self.write("a.py", "def broken(")
        self.write("b.py", "def f(x) -> None: pass")
        # When
        result = self.check_policy("a.py", "b.py")
        # Then
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(
            result.stdout,
            "b.py:1:7: TP001 missing type for parameter 'x'\n1 type policy violations in 2 Python files.\n",
        )
        self.assertRegex(result.stderr, r"^a\.py: .+\(a.py, line 1\)\n$")

    # Тест-кейс: Разные версии файла на диске и в индексе
    # allureid: 18fc82ba-b498-4b6a-98cd-4abb2a50b65d
    def test_staged_version(self) -> None:
        """Тест-кейс: Разные версии файла на диске и в индексе.

        Ожидается код 1. В отчёт попадает только индексированная версия выбранного Python-файла.
        """
        # Given
        self.git("init", "-q")
        self.write("src/a.py", "def f(x: Any) -> None: pass")
        self.write("src/info.txt", "x: dict")
        self.write("other.py", "x: dict")
        self.git("add", ".")
        self.write("src/a.py", "x: int")
        self.write("src/new.py", "x: dict")
        # When
        result = self.check_policy("--index", "src")
        # Then
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(
            result.stdout,
            "src/a.py:1:10: TP002 forbidden type 'Any'\n1 type policy violations in 1 Python files.\n",
        )
        self.assertEqual(result.stderr, "")

    # Тест-кейс: Пустая выборка индекса
    # allureid: b6f93eed-61fa-4432-9f5d-44568befe63d
    def test_empty_index_selection(self) -> None:
        """Тест-кейс: Пустая выборка индекса.

        Ожидается код 0. Перехода к файлам с диска нет.
        """
        # Given
        self.git("init", "-q")
        self.write("src/info.txt", "x: int")
        self.git("add", ".")
        self.write("src/a.py", "def f(x: Any) -> None: pass")
        # When
        result = self.check_policy("--index", "src")
        # Then
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "0 type policy violations in 0 Python files.\n")
        self.assertEqual(result.stderr, "")

    # Тест-кейс: Неразрешённый конфликт Python-файла
    # allureid: 6fa395b4-1970-4e9a-acfc-cec8744423d9
    def test_unmerged_file(self) -> None:
        """Тест-кейс: Неразрешённый конфликт Python-файла.

        Ожидается код 2. Сводка и частичные результаты отсутствуют.
        """
        # Given
        self.git("init", "-q")
        ours = self.git("hash-object", "-w", "--stdin", data="x: int").strip()
        theirs = self.git("hash-object", "-w", "--stdin", data="x: dict").strip()
        self.git(
            "update-index", "--index-info", data=f"100644 {ours} 2\tapp/a.py\n100644 {theirs} 3\tapp/a.py\n"
        )
        self.assertEqual([line.split()[2] for line in self.git("ls-files", "-u").splitlines()], ["2", "3"])
        # When
        result = self.check_policy("--index", "app")
        # Then
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr, "Cannot check the Git index: Unmerged Python file in the Git index: app/a.py\n"
        )

    # Тест-кейс: Индекс недоступен
    # allureid: e2b0f73c-39bc-4012-94b3-0985c5f800a8
    def test_unavailable_index(self) -> None:
        """Тест-кейс: Индекс недоступен.

        Ожидается код 2. Скрипт не выдаёт успешную сводку по файлам на диске.
        """
        # Given
        self.write("app/a.py", "x: int")
        # When
        result = self.check_policy("--index", "app")
        # Then
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertRegex(result.stderr, r"Cannot check the Git index: .+")

    # Тест-кейс: Новая TP002 на разных снимках одного файла
    # allureid: 4c33f123-a785-44a3-889b-c77dca3cfee6
    def test_snapshot_mapping(self) -> None:
        """Тест-кейс: Новая TP002 на разных снимках одного файла.

        Ожидается следующее поведение. Снимки с широкой формой дают одну TP002, остальные проходят.
        """
        # Given
        self.git("init", "-q")
        bad = (
            "from pydantic import JsonValue, TypeAdapter\n\n"
            "class Payload:\n"
            "    row: dict[str, JsonValue]\n\n"
            "adapter = TypeAdapter(dict[str, JsonValue])\n\n"
            "def read(row: list[dict[str, JsonValue]]) -> None:\n"
            "    local: dict[str, JsonValue] = {}\n"
        )
        good = bad.replace("row: list[dict[str, JsonValue]]", "row: list[Payload]")
        for staged, current in ((bad, good), (good, bad)):
            with self.subTest(staged_has_violation=staged == bad):
                self.write("src/a.py", staged)
                self.git("add", "src/a.py")
                self.write("src/a.py", current)
                # When
                disk = self.check_policy("src")
                index = self.check_policy("--index", "src")
                # Then
                self.assert_clean(disk if current == good else index, 1)
                self.assert_diagnostics(
                    index if staged == bad else disk,
                    "src/a.py:8:15: TP002 forbidden type 'JsonValue'",
                    "src/a.py:8:15: TP002 forbidden type 'dict'",
                )

    def commit_sample(self, source: str, name: str = "app/sample.py") -> None:
        self.git("init", "-q")
        self.write(name, source)
        self.git("add", ".")
        self.git(
            "-c",
            "user.name=Type Policy",
            "-c",
            "user.email=type-policy@example.test",
            "commit",
            "-qm",
            "base",
        )

    def stage_sample(self, source: str, name: str = "app/sample.py") -> None:
        self.write(name, source)
        self.git("add", name)

    def assert_diagnostics(self, result: subprocess.CompletedProcess[str], *expected: str) -> None:
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stderr, "")
        *lines, summary = result.stdout.splitlines()
        self.assertEqual(lines, list(expected))
        self.assertRegex(summary, rf"^{len(expected)} type policy violations in \d+ Python files\.$")

    def assert_missing_returns(
        self,
        result: subprocess.CompletedProcess[str],
        *functions: tuple[int, int, str],
    ) -> None:
        self.assert_diagnostics(
            result,
            *(
                f"app/sample.py:{line}:{column}: TP001 missing return type for function '{name}'"
                for line, column, name in functions
            ),
        )

    # Тест-кейс: Псевдоним из другого модуля проекта
    # allureid: c044c8dd-46d9-4763-84a9-12221acfb5c8
    def test_project_type_alias_uses_selected_snapshot(self) -> None:
        """Тест-кейс: Псевдоним из другого модуля проекта.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        self.write("app/__init__.py", "")
        self.write(
            "app/types.py",
            "from collections.abc import Mapping\nfrom typing import TypeAlias\n\nRow: TypeAlias = Mapping[str, int]",
        )
        source = (
            "from app.types import Row as Imported\n"
            "\n"
            'def load(row: "Imported") -> Imported | None:\n'
            "    return row"
        )
        self.commit_sample(source, "app/consumer.py")
        self.stage_sample(source.replace("return row", "return None"), "app/consumer.py")
        self.write("app/types.py", "Row = tuple[str, ...]")
        # When
        disk = self.check_policy()
        indexed = [self.check_policy(flag) for flag in ("--index", "--changed-functions")]
        # Then
        self.assert_diagnostics(
            disk,
            "app/consumer.py:3:15: TP006 use a named element type in 'tuple' instead of 'str'",
            "app/consumer.py:3:30: TP006 use a named element type in 'tuple' instead of 'str'",
        )
        for result in indexed:
            self.assert_diagnostics(
                result,
                "app/consumer.py:3:15: TP002 forbidden type 'Mapping'",
                "app/consumer.py:3:30: TP002 forbidden type 'Mapping'",
            )

    # Тест-кейс: Явный тип None для функций без результата
    # allureid: 1380d549-4039-4024-a984-f3dca99d21ba
    def test_explicit_none_return(self) -> None:
        """Тест-кейс: Явный тип None для функций без результата.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = (
            "def falls_through() -> None:\n"
            "    pass\n"
            "\n"
            "def bare_return() -> None:\n"
            "    return\n"
            "\n"
            "async def returns_none() -> None:\n"
            "    return None"
        )
        self.write("app/sample.py", source)
        # When
        clean = self.check_policy()
        self.write("app/sample.py", source.replace(" -> None", ""))
        result = self.check_policy()
        # Then
        self.assert_clean(clean, 1)
        self.assert_diagnostics(
            result,
            "app/sample.py:1:1: TP001 missing return type for function 'falls_through'",
            "app/sample.py:4:1: TP001 missing return type for function 'bare_return'",
            "app/sample.py:7:1: TP001 missing return type for function 'returns_none'",
        )

    # Тест-кейс: Изменённая функция, нетронутый сосед и контекст модуля
    # allureid: bef57f33-bb02-4d94-89c8-90b6f5e99538
    def test_changed_body_resolves_module_types(self) -> None:
        """Тест-кейс: Изменённая функция, нетронутый сосед и контекст модуля.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = (
            "from pydantic import BaseModel, TypeAdapter\n"
            "from typing import Any as Wide\n"
            "\n"
            "Alias = Wide\n"
            "\n"
            "class Payload(BaseModel):\n"
            "    value: dict[str, Wide]\n"
            "\n"
            "def untouched(value: int):\n"
            "    return value\n"
            "\n"
            "def edited(value) -> Alias:\n"
            "    local_value: dict[str, Wide] = {}\n"
            "    adapter = TypeAdapter(dict[str, Wide])\n"
            "    return value\n"
        )
        self.commit_sample(source)
        self.stage_sample(source.removesuffix("    return value\n") + "    return 2")
        # When
        result = self.check_policy("--changed-functions")
        # Then
        self.assert_diagnostics(
            result,
            "app/sample.py:12:12: TP001 missing type for parameter 'value'",
            "app/sample.py:12:22: TP002 forbidden type 'Any'",
        )

    # Тест-кейс: Изменение только сигнатуры
    # allureid: 1e69df5d-cfc5-422e-b8df-fd9e17f45b72
    def test_changed_signature(self) -> None:
        """Тест-кейс: Изменение только сигнатуры.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = "def load(key: str) -> str:\n    return key\n"
        self.commit_sample(source)
        self.stage_sample(source.replace(" -> str", ""))
        # When
        result = self.check_policy("--changed-functions")
        # Then
        self.assert_missing_returns(result, (1, 1, "load"))

    # Тест-кейс: Изменение только декоратора
    # allureid: 9a089c77-3835-46fd-818a-8a8c5ee46e31
    def test_changed_decorator(self) -> None:
        """Тест-кейс: Изменение только декоратора.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = (
            "class Example:\n"
            '    @registry.register("before")\n'
            "    def load(self, key: str):\n"
            "        return key\n"
        )
        self.commit_sample(source)
        self.stage_sample(source.replace("before", "after"))
        # When
        result = self.check_policy("--changed-functions")
        # Then
        self.assert_missing_returns(result, (3, 5, "load"))

    # Тест-кейс: Изменение только вложенной асинхронной функции
    # allureid: 2901e244-693c-494c-a256-4596751e2acc
    def test_changed_nested_function_only(self) -> None:
        """Тест-кейс: Изменение только вложенной асинхронной функции.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = "def outer(value: int):\n    async def inner():\n        return 1\n    return value\n"
        self.commit_sample(source)
        self.stage_sample(source.replace("return 1", "return 2"))
        # When
        result = self.check_policy("--changed-functions")
        # Then
        self.assert_missing_returns(result, (2, 5, "inner"))

    # Тест-кейс: Частичный индекс и три режима аудита
    # allureid: b11aff09-56b0-46f7-a23e-4244cb7e8013
    def test_changed_functions_use_partial_index(self) -> None:
        """Тест-кейс: Частичный индекс и три режима аудита.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = "def edited() -> int:\n    return 1\n\ndef legacy():\n    return 3\n"
        self.commit_sample(source)
        new = source.replace("return 1", "return 2")
        self.stage_sample(new.replace(" -> int", ""))
        self.write("app/sample.py", new.replace("def legacy():", "def legacy() -> int:"))
        # When
        first = self.check_policy("--changed-functions")
        self.stage_sample(new)
        self.write("app/sample.py", new.replace("def legacy():", "def legacy() -> int:"))
        changed = self.check_policy("--changed-functions")
        indexed = self.check_policy("--index")
        disk = self.check_policy()
        # Then
        self.assert_missing_returns(first, (1, 1, "edited"))
        self.assert_clean(changed, 1)
        self.assert_missing_returns(indexed, (4, 1, "legacy"))
        self.assert_clean(disk, 1)

    # Тест-кейс: Новые файлы в стандартной области
    # allureid: 8fcb5a6e-966a-4510-a6ac-1298d65f8885
    def test_changed_new_files_and_default_paths(self) -> None:
        """Тест-кейс: Новые файлы в стандартной области.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        self.commit_sample("def clean() -> None: pass", "seed.py")
        source = "def first():\n    pass\n\nasync def second():\n    pass\n"
        paths = (".githooks/check_type_policy.py", "app/new.py", "run.py", "scripts/new.py")
        for path in (*paths, ".githooks/ignored.py", "tests/ignored.py"):
            self.stage_sample(source, path)
        # When
        result = self.check_policy("--changed-functions")
        # Then
        self.assert_diagnostics(
            result,
            *(
                f"{path}:{line}:1: TP001 missing return type for function '{name}'"
                for path in paths
                for line, name in ((1, "first"), (4, "second"))
            ),
        )

    # Тест-кейс: Первый коммит без HEAD
    # allureid: 6012931c-5753-4960-a19d-e733e4706bd4
    def test_changed_functions_before_first_commit(self) -> None:
        """Тест-кейс: Первый коммит без HEAD.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        self.git("init", "-q")
        self.stage_sample("def missing():\n    pass\n\ndef valid() -> None:\n    return None\n")
        # When
        result = self.check_policy("--changed-functions")
        # Then
        self.assert_missing_returns(result, (1, 1, "missing"))

    # Тест-кейс: Удаление строки собственного тела
    # allureid: 418f7ec1-afce-440b-9367-3ed8b6981e5d
    def test_changed_functions_own_deleted_line(self) -> None:
        """Тест-кейс: Удаление строки собственного тела.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = "def trimmed():\n    value = 1\n    print(value)\n\ndef neighbor():\n    pass\n"
        self.commit_sample(source)
        self.stage_sample(source.replace("    print(value)\n", ""))
        # When
        result = self.check_policy("--changed-functions")
        # Then
        self.assert_missing_returns(result, (1, 1, "trimmed"))

    # Тест-кейс: Полное удаление функции
    # allureid: 4664cffd-77da-4a48-b6f2-93edc34c716d
    def test_changed_functions_skip_deleted_definition(self) -> None:
        """Тест-кейс: Полное удаление функции.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = "def removed():\n    pass\n\ndef kept():\n    return 1\n"
        self.commit_sample(source)
        self.stage_sample(source.split("\n\n", 1)[1])
        # When
        result = self.check_policy("--changed-functions")
        # Then
        self.assert_clean(result, 1)

    # Тест-кейс: Переименование Python-файла с тем же содержимым
    # allureid: ded6e579-0f20-453c-a0a8-f8c80df063e7
    def test_changed_functions_skip_unchanged_rename(self) -> None:
        """Тест-кейс: Переименование Python-файла с тем же содержимым.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        self.commit_sample("def legacy(): pass", "app/old.py")
        self.git("mv", "app/old.py", "app/new.py")
        # When
        result = self.check_policy("--changed-functions")
        # Then
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("TP001", result.stdout)

    # Тест-кейс: Правка уровня модуля и сдвиг объявления
    # allureid: 9417b269-c5db-41eb-92ed-e87a1cc8400a
    def test_changed_functions_skip_module_only_edit(self) -> None:
        """Тест-кейс: Правка уровня модуля и сдвиг объявления.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = "def legacy(): pass"
        self.commit_sample(source)
        self.stage_sample("row: dict\n\n" + source)
        # When
        result = self.check_policy("--changed-functions")
        # Then
        self.assert_clean(result, 1)

    # Тест-кейс: Пустая выборка при совпадении индекса с HEAD
    # allureid: 6a8fb2fc-ac99-423c-ab03-7ddf9c5887fd
    def test_changed_functions_empty_selection(self) -> None:
        """Тест-кейс: Пустая выборка при совпадении индекса с HEAD.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        self.commit_sample("def legacy(): pass")
        self.write("app/sample.py", "def legacy(): return 42")
        self.write("app/new.py", "def f(): pass")
        # When
        result = self.check_policy("--changed-functions")
        # Then
        self.assert_clean(result, 0)

    # Тест-кейс: Синтаксическая ошибка среди отобранных файлов
    # allureid: 7852588f-7ab8-4d90-8f8d-c8e6a8e1ddbf
    def test_changed_functions_syntax_error_takes_priority(self) -> None:
        """Тест-кейс: Синтаксическая ошибка среди отобранных файлов.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        self.commit_sample("def f() -> None: pass")
        self.stage_sample("def f(): pass")
        self.stage_sample("def broken(", "app/broken.py")
        self.write("app/sample.py", "def f() -> None: pass")
        self.write("app/broken.py", "def fixed() -> None: pass")
        # When
        result = self.check_policy("--changed-functions")
        # Then
        self.assertEqual(result.returncode, 2)
        self.assertIn("app/broken.py:", result.stderr)
        self.assertIn("app/sample.py:1:1: TP001 missing return type for function 'f'", result.stdout)

    def assert_http_audit(
        self,
        result: subprocess.CompletedProcess[str],
        source: str,
        *expected: tuple[str, str],
        path: str = HTTP_ROUTES,
        files: int = 1,
        broken: str | None = None,
    ) -> None:
        # A caret marks the expected column within a source fragment unique to this fixture.
        diagnostics = []
        for code, marker in expected:
            before, after = marker.split("^")
            self.assertEqual(source.count(before + after), 1, marker)
            offset = source.index(before + after) + len(before)
            line = source.count("\n", 0, offset) + 1
            column = offset - source.rfind("\n", 0, offset)
            diagnostics.append((line, column, code))
        self.assertEqual(
            result.returncode, 2 if broken else int(bool(expected)), result.stdout + result.stderr
        )
        if broken:
            self.assertTrue(result.stderr.startswith(f"{broken}: "), result.stderr)
            self.assertEqual(len(result.stderr.splitlines()), 1)
        else:
            self.assertEqual(result.stderr, "")
        *lines, summary = result.stdout.splitlines()
        self.assertEqual(summary, f"{len(expected)} type policy violations in {files} Python files.")
        self.assertEqual(len(lines), len(expected))
        for line, (row, column, code) in zip(lines, sorted(diagnostics), strict=True):
            self.assertTrue(line.startswith(f"{path}:{row}:{column}: {code} "), line)

    def test_http_policy(self) -> None:
        """Тест-кейс: Диагностики HTTP-обработчиков.

        Ожидается, что каждый маршрут получит указанные в его кейсе диагностики.
        """
        # Given
        cases = (
            # Тест-кейс: Прямая аннотация базовым Response
            # allureid: fe6764f6-a64b-423a-8bca-670ec7a61742
            HttpCase(
                "response_annotation",
                "from fastapi import Response\n"
                "\n"
                '@router.get("/item")\n'
                "def load() -> Response:\n"
                "    return JSONResponse({})\n",
                (("TP003", "-> ^Response"),),
            ),
            # Тест-кейс: Базовый Response под импортированным именем
            # allureid: 6f3a1c76-a044-4b7a-ab65-c26fe106e0e1
            HttpCase(
                "response_import",
                "from starlette.responses import Response as RawResponse\n"
                "\n"
                '@router.get("/item")\n'
                "async def load() -> RawResponse:\n"
                "    return JSONResponse({})\n",
                (("TP003", "-> ^RawResponse"),),
            ),
            # Тест-кейс: Базовый Response в прямом объединении
            # allureid: 1b916ba5-e885-4bcf-979d-8ead1fb4e8a3
            HttpCase(
                "response_union",
                "from fastapi import Response\n"
                "\n"
                '@router.get("/item", response_model=None)\n'
                "def load() -> Product | Response:\n"
                '    return Product(article="A")\n',
                (("TP003", "-> ^Product | Response"), ("TP005", "-> ^Product | Response")),
            ),
            # Тест-кейс: Базовый Response в локальном объявлении type
            # allureid: 121c5f9c-895d-45af-9de6-d13a8a2560ef
            HttpCase(
                "response_type_alias",
                "from fastapi import Response\n"
                "\n"
                "type Result = Product | Response\n"
                "\n"
                '@router.get("/item", response_model=None)\n'
                "def load() -> Result:\n"
                '    return Product(article="A")\n',
                (("TP003", "-> ^Result"),),
            ),
            # Тест-кейс: Базовый Response в межмодульном псевдониме
            # allureid: c5d82216-9d8b-43ab-85bc-c14a16a44fd9
            HttpCase(
                "response_imported_type_alias",
                "from app.outputs import Product, Result as RouteResult\n"
                "\n"
                '@router.get("/item", response_model=None)\n'
                "def load() -> RouteResult:\n"
                '    return Product(article="A")\n',
                (("TP003", "-> ^RouteResult"),),
                module=(
                    "app/outputs.py",
                    "import starlette.responses as transport\n"
                    "\n"
                    "from pydantic import BaseModel\n"
                    "\n"
                    "class Product(BaseModel):\n"
                    "    article: str\n"
                    "\n"
                    "type Result = Product | transport.Response\n",
                ),
            ),
            # Тест-кейс: Прямой возврат экземпляра базового Response
            # allureid: f0db04df-ef34-4e86-b997-7436abb5ae28
            HttpCase(
                "response_constructor",
                "from fastapi import Response as RawResponse\n"
                "\n"
                '@router.get("/item")\n'
                "def load() -> JSONResponse:\n"
                '    return RawResponse(content="{}")\n',
                (("TP003", "return ^RawResponse("),),
            ),
            # Тест-кейс: Конкретный HTTP-ответ и входной Response
            # allureid: 828f2fd9-7e6b-4192-b824-b4dd657190a8
            HttpCase(
                "response_parameter",
                "from fastapi import Response\n"
                "\n"
                '@router.get("/item")\n'
                "def load(response: Response) -> JSONResponse:\n"
                "    response.status_code = 201\n"
                '    return JSONResponse({"ok": True}, status_code=201)\n',
            ),
            # Тест-кейс: Ограничение проверки возврата прямым вызовом
            # allureid: 1cb16edb-1d5e-472c-af88-0206e841df56
            HttpCase(
                "response_helper",
                "from fastapi import Response as RawResponse\n"
                "\n"
                "def make_result() -> RawResponse:\n"
                '    return RawResponse(content="{}")\n'
                "\n"
                '@router.get("/item")\n'
                "def load() -> JSONResponse:\n"
                "    return make_result()\n",
            ),
            # Тест-кейс: Чтение query_params у параметра Request
            # allureid: 63b518e5-4632-4706-a60c-0559df1e2a04
            HttpCase(
                "request_query_params",
                '@router.get("/item")\n'
                "def load(http_request: Request) -> Product:\n"
                '    return Product(article=http_request.query_params.get("article", ""))\n',
                (("TP004", "^def load"),),
            ),
            # Тест-кейс: Отдельное поле Query вместе с Request
            # allureid: aeabe8aa-9152-4e68-a171-e884a879b650
            HttpCase(
                "request_query_default",
                '@router.get("/item")\n'
                "async def load(request: Request, article: str = Query(...)) -> Product:\n"
                "    return Product(article=article)\n",
                (("TP004", "^async def load"),),
            ),
            # Тест-кейс: Именованная модель query в Annotated
            # allureid: 072ce17b-79fb-4ff9-9960-74976f9c7bb4
            HttpCase(
                "query_model",
                "from typing import Annotated\n"
                "\n"
                '@router.get("/item")\n'
                "def load(request: Request, filters: Annotated[ProductQuery, Query()]) -> Product:\n"
                "    return Product(article=filters.article)\n",
                remove_query_model=(
                    (", filters: Annotated[ProductQuery, Query()]", ""),
                    ("filters.article", 'request.query_params.get("article", "")'),
                ),
            ),
            # Тест-кейс: Чтение query_params при наличии именованной модели
            # allureid: cc95734c-85b1-43c1-940f-9576202fbff8
            HttpCase(
                "raw_query_with_model",
                "from typing import Annotated\n"
                '@router.get("/item")\n'
                "def load(request: Request, filters: Annotated[ProductQuery, Query()]) -> Product:\n"
                '    return Product(article=request.query_params.get("article", filters.article))\n',
                (("TP004", "^def load"),),
            ),
            # Тест-кейс: Импорт Request, Annotated и Query под псевдонимами
            # allureid: ca42e2d6-a86d-4dd8-b8ca-3fbbb55a01a7
            HttpCase(
                "query_model_aliased",
                "from fastapi import Query as UrlQuery, Request as WebRequest\n"
                "from typing import Annotated as WithMetadata\n"
                "\n"
                '@router.get("/item")\n'
                "def load(\n"
                "    request: WebRequest,\n"
                '    filters: WithMetadata[ProductQuery, UrlQuery(description="Фильтры")],\n'
                "    article: str = UrlQuery(...),\n"
                ") -> Product:\n"
                "    return Product(article=article or filters.article)\n",
                remove_query_model=(
                    ('    filters: WithMetadata[ProductQuery, UrlQuery(description="Фильтры")],\n', ""),
                    ("article or filters.article", "article"),
                ),
            ),
            # Тест-кейс: Скалярный Annotated с Query
            # allureid: e3a0c644-6f13-46a7-978b-0fb5e1bd4370
            HttpCase(
                "query_scalar_annotation",
                "from typing import Annotated\n"
                "\n"
                '@router.get("/item")\n'
                "def load(request: Request, article: Annotated[int, Query()]) -> Product:\n"
                "    return Product(article=str(article))\n",
                (("TP004", "^def load"),),
            ),
            # Тест-кейс: Метаданные с одноимённой функцией Query
            # allureid: ac75fa35-10d1-4f38-b5be-1d969675bd51
            HttpCase(
                "query_foreign_metadata",
                "from typing import Annotated\n"
                "from fastapi import Query as FastApiQuery\n"
                "from app.metadata import Query\n"
                "\n"
                '@router.get("/item")\n'
                "def load(request: Request, filters: Annotated[ProductQuery, Query()],\n"
                "         article: str = FastApiQuery(...)) -> Product:\n"
                "    return Product(article=article or filters.article)\n",
                (("TP004", "^def load"),),
                module=(
                    "app/metadata.py",
                    'def Query() -> str: return "marker"\n',
                ),
            ),
            # Тест-кейс: Перенос исходной строки запроса в редирект
            # allureid: 3ddeacff-a42e-435b-8277-096f1ca5ff1a
            HttpCase(
                "request_redirect",
                '@router.get("/old")\n'
                "def move(request: Request) -> RedirectResponse:\n"
                '    return RedirectResponse("/new?" + request.url.query)\n',
            ),
            # Тест-кейс: Получение пользователя и заголовка через Request
            # allureid: fa503d2c-4b52-4a00-a572-dcc4664e7d47
            HttpCase(
                "request_state_and_headers",
                '@router.get("/me")\n'
                "def profile(request: Request) -> Product:\n"
                "    user = request.state.user\n"
                '    trace_id = request.headers.get("x-trace-id")\n'
                "    return Product(article=trace_id or user.name)\n",
            ),
            # Тест-кейс: Параметр пути и типизированное JSON-тело
            # allureid: bc7a6830-9a77-4017-8926-ccc4e26a6e26
            HttpCase(
                "request_path_and_body",
                '@router.post("/items/{item_id}")\n'
                "def save(request: Request, item_id: int, payload: Product) -> Product:\n"
                "    return payload\n",
            ),
            # Тест-кейс: Отдельный Query в обработчике без Request
            # allureid: 8f0ccc07-5517-40c5-a51d-2026550a918d
            HttpCase(
                "query_without_request",
                '@router.get("/item")\n'
                "def load(article: str = Query(...)) -> Product:\n"
                "    return Product(article=article)\n",
            ),
            # Тест-кейс: Чтение query_params во вспомогательной функции
            # allureid: 2cb25f20-aa08-414b-a619-4e854443505c
            HttpCase(
                "query_helper",
                "def read_article(request: Request) -> str:\n"
                '    return request.query_params.get("article", "")\n'
                "\n"
                '@router.get("/item")\n'
                "def load(request: Request) -> Product:\n"
                "    return Product(article=read_article(request))\n",
                (("TP004", "^def read_article"),),
            ),
            # Тест-кейс: Чтение query_params во вложенной функции
            # allureid: cdd777ea-a01f-4cac-86f7-e792cd05150c
            HttpCase(
                "query_nested",
                '@router.get("/item")\n'
                "def load(request: Request) -> Product:\n"
                "    def read_article(request: Request) -> str:\n"
                '        return request.query_params.get("article", "")\n'
                "    return Product(article=read_article(request))\n",
                (("TP004", "    ^def read_article"),),
            ),
            # Тест-кейс: Передача типизированных полей модели обычной функции
            # allureid: ccb64e54-a1c9-4608-a46a-33bcdf90e089
            HttpCase(
                "typed_query_helper",
                "from typing import Annotated\n"
                "def read_article(article: str) -> Product:\n"
                "    return Product(article=article)\n"
                '@router.get("/item")\n'
                "def load(request: Request, filters: Annotated[ProductQuery, Query()]) -> Product:\n"
                "    return read_article(filters.article)\n",
            ),
            # Тест-кейс: Одноимённый атрибут у другого параметра
            # allureid: aadb8ea8-c67f-4a6f-b975-80c8c0214b8b
            HttpCase(
                "query_other_object",
                "class Payload(BaseModel):\n"
                "    query_params: str\n"
                "\n"
                '@router.post("/items")\n'
                "def load(request: Request, data: Payload) -> Product:\n"
                "    return Product(article=data.query_params)\n",
            ),
            # Тест-кейс: Прямое объединение через вертикальную черту
            # allureid: 9faca7f4-08bb-4cea-a9a7-12ef227a41a4
            HttpCase(
                "union_operator",
                '@router.get("/item", response_model=None)\n'
                "def load() -> Product | HTMLResponse:\n"
                '    return Product(article="A")\n',
                (("TP005", "-> ^Product | HTMLResponse"),),
            ),
            # Тест-кейс: Прямое объединение через Union
            # allureid: 025bb27f-33a9-4797-a64e-fb498afaa73c
            HttpCase(
                "union_annotation",
                "from typing import Union\n"
                "\n"
                '@router.get("/item", response_model=None)\n'
                "def load() -> Union[Product, HTMLResponse]:\n"
                '    return Product(article="A")\n',
                (("TP005", "-> ^Union[Product"),),
            ),
            # Тест-кейс: Прямое объединение через Optional
            # allureid: b510cb69-5c71-4ce9-af48-0fffd33087a9
            HttpCase(
                "optional_annotation",
                "from typing import Optional\n"
                "\n"
                '@router.get("/item")\n'
                "def load() -> Optional[Product]:\n"
                "    return None\n",
                (("TP005", "-> ^Optional[Product]"),),
            ),
            # Тест-кейс: Объединение в обычном присваивании
            # allureid: fdd5535f-c0c5-46b5-ad17-7eab468a7284
            HttpCase(
                "union_assignment",
                "Result = Product | HTMLResponse\n"
                "\n"
                '@router.get("/item", response_model=None)\n'
                "def load() -> Result:\n"
                '    return Product(article="A")\n',
                (("TP005", "-> ^Result"),),
            ),
            # Тест-кейс: Объединение через typing.TypeAlias
            # allureid: 238f42a4-9763-4dad-a919-1b8c746135d2
            HttpCase(
                "union_typealias",
                "from typing import TypeAlias as Alias, Union\n"
                "\n"
                "Result: Alias = Union[Product, HTMLResponse]\n"
                "\n"
                '@router.get("/item", response_model=None)\n'
                "def load() -> Result:\n"
                '    return Product(article="A")\n',
                (("TP005", "-> ^Result"),),
            ),
            # Тест-кейс: Именованный результат с DTO, HTML и редиректом
            # allureid: ae40c8d3-9c99-4392-a5d7-88cd8c21fcb9
            HttpCase(
                "yandex_mixed_result",
                "from typing import Annotated\n"
                "\n"
                "class YandexQuery(BaseModel):\n"
                '    data: str = ""\n'
                '    article: str = ""\n'
                '    store: str = ""\n'
                "\n"
                "class YandexProductsResponse(BaseModel):\n"
                "    products: list[Product]\n"
                "\n"
                "class YandexProductResponse(BaseModel):\n"
                "    product: Product\n"
                "\n"
                "class YandexEconomicsError(BaseModel):\n"
                "    error: str\n"
                "\n"
                "type YandexEconomicsResult = (\n"
                "    YandexProductsResponse | YandexProductResponse | YandexEconomicsError\n"
                "    | HTMLResponse | RedirectResponse\n"
                ")\n"
                "\n"
                '@router.get("/sales/unit-economics-1c/yandex-market", response_model=None)\n'
                "async def yandex(\n"
                "    request: Request,\n"
                "    query: Annotated[YandexQuery, Query()],\n"
                ") -> YandexEconomicsResult:\n"
                '    if request.url.path.endswith("/"):\n'
                '        return RedirectResponse("/sales/unit-economics-1c/yandex-market")\n'
                '    if query.data != "1":\n'
                '        return HTMLResponse("<main>Юнит-экономика</main>")\n'
                "    if query.article and not query.store:\n"
                '        return YandexEconomicsError(error="Укажите магазин")\n'
                "    if query.article:\n"
                "        return YandexProductResponse(product=Product(article=query.article))\n"
                "    return YandexProductsResponse(products=[])\n",
            ),
            # Тест-кейс: Импорт псевдонима, объявленного оператором type
            # allureid: 764de55b-5bc9-401e-b716-4fb572deca92
            HttpCase(
                "union_imported_type",
                "from app.outputs import Product, Result as RouteResult\n"
                "\n"
                '@router.get("/item", response_model=None)\n'
                "def load() -> RouteResult:\n"
                '    return Product(article="A")\n',
                module=(
                    "app/outputs.py",
                    "from fastapi.responses import JSONResponse\n"
                    "from pydantic import BaseModel\n"
                    "\n"
                    "class Product(BaseModel):\n"
                    "    article: str\n"
                    "\n"
                    "type Result = Product | JSONResponse\n",
                ),
            ),
            # Тест-кейс: Прямой возврат именованного DTO
            # allureid: ae1cd417-cb2b-43c2-99d3-b35175c39d10
            HttpCase(
                "single_dto",
                '@router.get("/item")\ndef load() -> Product:\n    return Product(article="A")\n',
            ),
            # Тест-кейс: Вложенное объединение в контейнере
            # allureid: de02fe13-7ffe-4334-8de8-ae14dc45a419
            HttpCase(
                "union_inside_container",
                '@router.get("/items")\n'
                "def load() -> list[Product | None]:\n"
                '    return [Product(article="A"), None]\n',
            ),
            # Тест-кейс: Запрещённый тип внутри объявления type
            # allureid: 5b12cfc5-4413-48d5-a783-de9647d44343
            HttpCase(
                "forbidden_type_inside_alias",
                "type Result = Product | dict[str, int]\n"
                "\n"
                '@router.get("/item", response_model=None)\n'
                "def load() -> Result:\n"
                '    return Product(article="A")\n',
                (("TP002", "-> ^Result"),),
            ),
            # Тест-кейс: HTTP-декоратор FastAPI.api_route
            # allureid: 94b2d994-cf86-4a93-8e16-bcb96a0a21eb
            HttpCase(
                "fastapi_api_route",
                "from fastapi import FastAPI as WebApp, Response\n"
                "\n"
                "api = WebApp()\n"
                "\n"
                '@api.api_route("/item", methods=["GET", "POST"])\n'
                "async def load() -> Response:\n"
                "    return JSONResponse({})\n",
                (("TP003", "-> ^Response"),),
            ),
            # Тест-кейс: HTTP-декоратор импортированного APIRouter
            # allureid: 8e856b45-fcd4-45ed-90ef-3a142e0f6ef9
            HttpCase(
                "imported_router",
                "from app.routes_registry import stock_router as http_router\n"
                "\n"
                '@http_router.post("/item", response_model=None)\n'
                "def create() -> Product | JSONResponse:\n"
                '    return Product(article="A")\n',
                (("TP005", "-> ^Product | JSONResponse"),),
                module=(
                    "app/routes_registry.py",
                    'from fastapi import APIRouter as Router\n\nstock_router = Router(prefix="/stock")\n',
                ),
            ),
            # Тест-кейс: Зависимость, подключённая через Depends
            # allureid: 5dfdaf16-9b39-4621-918c-e96e7ebbc524
            HttpCase(
                "depends",
                "from typing import Annotated\n"
                "from fastapi import Depends, Response\n"
                "\n"
                "def dependency(request: Request, marker) -> Product | Response:\n"
                '    request.query_params.get("article")\n'
                '    return Response(content="ok")\n'
                "\n"
                '@router.get("/item")\n'
                "def load(product: Annotated[Product, Depends(dependency)]) -> Product:\n"
                "    return product\n",
                (("TP004", "^def dependency"), ("TP001", ", ^marker)")),
            ),
            # Тест-кейс: Middleware FastAPI с прежней проверкой сигнатур
            # allureid: f7e1eec8-c401-40c6-8b55-c409a4bb653e
            HttpCase(
                "middleware",
                "from typing import Any\n"
                "from fastapi import FastAPI, Response\n"
                "\n"
                "api = FastAPI()\n"
                "\n"
                '@api.middleware("http")\n'
                "async def middleware(request: Request, call_next: Any) -> Response | JSONResponse:\n"
                '    request.query_params.get("article")\n'
                "    return await call_next(request)\n",
                (("TP004", "^async def middleware"), ("TP002", "call_next: ^Any")),
            ),
            # Тест-кейс: WebSocket на распознанном APIRouter
            # allureid: 1a412205-24e1-483d-a68d-12a569686b8d
            HttpCase(
                "websocket",
                "from fastapi import Response, WebSocket\n"
                "\n"
                '@router.websocket("/ws")\n'
                "async def socket_handler(socket: WebSocket, marker) -> Response | JSONResponse:\n"
                '    return Response(content="closed")\n',
                (("TP001", ", ^marker)"),),
            ),
            # Тест-кейс: Обычная функция с признаками HTTP-нарушений
            # allureid: f5420b94-0bfb-4385-95f4-06694a96cacc
            HttpCase(
                "plain_function",
                "from typing import Any\n"
                "from fastapi import Response\n"
                "\n"
                "def helper(request: Request, value: Any, flag) -> Product | Response:\n"
                '    request.query_params.get("article")\n'
                '    return Response(content="ok")\n',
                (("TP004", "^def helper"), ("TP002", "value: ^Any"), ("TP001", ", ^flag)")),
            ),
            # Тест-кейс: Одноимённый декоратор get стороннего объекта
            # allureid: cafabe43-576a-4331-8e18-a43124ec68cf
            HttpCase(
                "foreign_router",
                "from app.registry import Registry\n"
                "from fastapi import Response\n"
                "\n"
                "registry = Registry()\n"
                "\n"
                '@registry.get("/item")\n'
                "def load(request: Request) -> Product | Response:\n"
                '    return Response(content=request.query_params.get("article", ""))\n',
                (("TP004", "^def load"),),
                module=(
                    "app/registry.py",
                    "class Registry:\n"
                    "    def get(self, name: str):\n"
                    "        def register(handler):\n"
                    "            return handler\n"
                    "        return register\n",
                ),
            ),
        )
        for case in cases:
            with self.subTest(case=case.name):
                source = HTTP_FIXTURE + case.source
                if case.module is not None:
                    self.write(*case.module)
                self.write(HTTP_ROUTES, source)
                # When
                result = self.check_policy(HTTP_ROUTES)
                # Then
                self.assert_http_audit(result, source, *case.expected)
                if case.remove_query_model:
                    # Given
                    for old, new in case.remove_query_model:
                        self.assertIn(old, source)
                        source = source.replace(old, new)
                    self.write(HTTP_ROUTES, source)
                    # When
                    result = self.check_policy(HTTP_ROUTES)
                    # Then
                    self.assert_http_audit(result, source, ("TP004", "^def load"))

    # Тест-кейс: Выбор изменённого хелпера с чтением query_params
    # allureid: f206e09a-bac5-4dc1-aa54-fc6d998f2b4e
    def test_changed_request_query_helper(self) -> None:
        """Тест-кейс: Выбор изменённого хелпера с чтением query_params.

        Ожидается TP004 только у изменённой функции в каждом выбранном снимке.
        """
        # Given
        source = (
            "from datetime import date\n"
            "from starlette.requests import Request as WebRequest\n"
            "\n"
            "def unit_economics_period(request: WebRequest, last_complete_day: date) -> int:\n"
            "    return 7\n"
            "\n"
            "def read_legacy(request: WebRequest) -> str:\n"
            '    return request.query_params.get("article", "")\n'
        )
        self.commit_sample(source, HTTP_ROUTES)
        changed_source = source.replace(
            "return 7", 'return int(request.query_params.get("period_days", "7"))'
        )
        self.write(HTTP_ROUTES, changed_source)
        # When
        before_staging = self.check_policy("--changed-functions", HTTP_ROUTES)
        worktree = self.check_policy("--changed-functions", "--worktree", HTTP_ROUTES)
        self.stage_sample(changed_source, HTTP_ROUTES)
        staged = self.check_policy("--changed-functions", HTTP_ROUTES)
        # Then
        self.assert_clean(before_staging, 0)
        self.assert_http_audit(worktree, changed_source, ("TP004", "^def unit_economics_period"))
        self.assert_http_audit(staged, changed_source, ("TP004", "^def unit_economics_period"))

    def assert_http_route_violations(
        self,
        result: subprocess.CompletedProcess[str],
        source: str,
        *routes: str,
        path: str = HTTP_ROUTES,
        files: int = 1,
        broken: str | None = None,
    ) -> None:
        expected = []
        for route in routes:
            signature = next(line for line in source.splitlines() if line.startswith(f"def {route}("))
            prefix, _, annotation = signature.partition(" -> ")
            location = prefix + " -> ^" + annotation
            expected.extend((("TP004", f"^def {route}("), ("TP003", location), ("TP005", location)))
        self.assert_http_audit(result, source, *expected, path=path, files=files, broken=broken)

    # Тест-кейс: Правка только тела HTTP-обработчика
    # allureid: 1dc50ec3-4df8-40d5-91f2-43c351e06df4
    def test_http_changed_route_body(self) -> None:
        """Тест-кейс: Правка только тела HTTP-обработчика.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = HTTP_GIT_FIXTURE + HTTP_LOAD + "\n" + HTTP_NEIGHBOR
        self.commit_sample(source, HTTP_ROUTES)
        staged = source.replace('"A"', '"B"')
        self.stage_sample(staged, HTTP_ROUTES)
        # When
        result = self.check_policy("--changed-functions", HTTP_ROUTES)
        # Then
        self.assert_http_route_violations(result, staged, "load")

    # Тест-кейс: Правка только сигнатуры HTTP-обработчика
    # allureid: 9d6397b7-1eb8-4355-a26f-1bbf405d378a
    def test_http_changed_route_signature(self) -> None:
        """Тест-кейс: Правка только сигнатуры HTTP-обработчика.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = HTTP_GIT_FIXTURE + HTTP_LOAD + "\n" + HTTP_NEIGHBOR
        self.commit_sample(source.replace("-> Product | Response", "-> Product", 1), HTTP_ROUTES)
        self.stage_sample(source, HTTP_ROUTES)
        # When
        result = self.check_policy("--changed-functions", HTTP_ROUTES)
        # Then
        self.assert_http_route_violations(result, source, "load")

    # Тест-кейс: Правка только HTTP-декоратора
    # allureid: 82a3c81a-0e5d-4430-bad7-c1370b22599d
    def test_http_changed_route_decorator(self) -> None:
        """Тест-кейс: Правка только HTTP-декоратора.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = HTTP_GIT_FIXTURE + HTTP_LOAD + "\n" + HTTP_NEIGHBOR
        self.commit_sample(source, HTTP_ROUTES)
        staged = source.replace('@router.get("/item"', '@router.post("/item"')
        self.stage_sample(staged, HTTP_ROUTES)
        # When
        result = self.check_policy("--changed-functions", HTTP_ROUTES)
        # Then
        self.assert_http_route_violations(result, staged, "load")

    # Тест-кейс: Новый HTTP-обработчик в существующем файле
    # allureid: 2dcb840a-8971-4cbb-ab50-a769219f06a5
    def test_http_new_route(self) -> None:
        """Тест-кейс: Новый HTTP-обработчик в существующем файле.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        self.commit_sample(HTTP_GIT_FIXTURE + HTTP_NEIGHBOR, HTTP_ROUTES)
        source = HTTP_GIT_FIXTURE + HTTP_LOAD + "\n" + HTTP_NEIGHBOR
        self.stage_sample(source, HTTP_ROUTES)
        # When
        result = self.check_policy("--changed-functions", HTTP_ROUTES)
        # Then
        self.assert_http_route_violations(result, source, "load")

    # Тест-кейс: Удаление строки из сохранившегося маршрута
    # allureid: 938151e6-25e3-4de4-bbee-7e50b639cff1
    def test_http_deleted_route_body_line(self) -> None:
        """Тест-кейс: Удаление строки из сохранившегося маршрута.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = HTTP_GIT_FIXTURE + HTTP_LOAD + "\n" + HTTP_NEIGHBOR
        self.commit_sample(
            source.replace("    return Product", "    unused = 1\n    return Product", 1), HTTP_ROUTES
        )
        self.stage_sample(source, HTTP_ROUTES)
        # When
        result = self.check_policy("--changed-functions", HTTP_ROUTES)
        # Then
        self.assert_http_route_violations(result, source, "load")

    # Тест-кейс: Правка только вложенной функции
    # allureid: e0ef4b14-4bc3-4785-9ff2-969aa87749d2
    def test_http_changed_route_nested_function(self) -> None:
        """Тест-кейс: Правка только вложенной функции.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = (HTTP_GIT_FIXTURE + HTTP_LOAD).replace(
            "    article =", '    def label(): return "A"\n    article ='
        )
        self.commit_sample(source, HTTP_ROUTES)
        staged = source.replace('return "A"', 'return "B"')
        self.stage_sample(staged, HTTP_ROUTES)
        # When
        result = self.check_policy("--changed-functions", HTTP_ROUTES)
        # Then
        self.assert_http_audit(result, staged, ("TP001", "    ^def label"))
        self.assertIn("TP001 missing return type for function 'label'", result.stdout)

    # Тест-кейс: Полное удаление HTTP-обработчика
    # allureid: 49c5e30b-5f7a-4be5-92de-2efdd98f4f2c
    def test_http_deleted_route(self) -> None:
        """Тест-кейс: Полное удаление HTTP-обработчика.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        self.commit_sample(HTTP_GIT_FIXTURE + HTTP_LOAD + "\n" + HTTP_NEIGHBOR, HTTP_ROUTES)
        staged = HTTP_GIT_FIXTURE + HTTP_NEIGHBOR
        self.stage_sample(staged, HTTP_ROUTES)
        # When
        changed = self.check_policy("--changed-functions", HTTP_ROUTES)
        indexed = self.check_policy("--index", HTTP_ROUTES)
        # Then
        self.assert_clean(changed, 1)
        self.assert_http_route_violations(indexed, staged, "neighbor")

    # Тест-кейс: Перенос Python-файла без правок
    # allureid: d6b931f4-f7a1-4656-8b75-4cea87f11fe0
    def test_http_renamed_route_file(self) -> None:
        """Тест-кейс: Перенос Python-файла без правок.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = HTTP_GIT_FIXTURE + HTTP_LOAD
        self.commit_sample(source, HTTP_ROUTES)
        self.git("mv", HTTP_ROUTES, "app/moved.py")
        # When
        changed = self.check_policy("--changed-functions", "app")
        indexed = self.check_policy("--index", "app")
        # Then
        self.assert_clean(changed, 0)
        self.assert_http_route_violations(indexed, source, "load", path="app/moved.py")

    # Тест-кейс: Незастейдженная правка HTTP-обработчика
    # allureid: de368762-c57c-4be6-8934-c12edc2bdf97
    def test_http_unstaged_route(self) -> None:
        """Тест-кейс: Незастейдженная правка HTTP-обработчика.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = HTTP_GIT_FIXTURE + HTTP_LOAD
        clean = source.replace(" -> Product | Response:", " -> Product:").replace(
            '    article = request.query_params.get("article", "A")\n    return Product(article=article)',
            '    return Product(article="A")',
        )
        self.commit_sample(clean, HTTP_ROUTES)
        self.write(HTTP_ROUTES, source)
        # When
        changed = self.check_policy("--changed-functions", HTTP_ROUTES)
        indexed = self.check_policy("--index", HTTP_ROUTES)
        disk = self.check_policy(HTTP_ROUTES)
        # Then
        self.assert_clean(changed, 0)
        self.assert_clean(indexed, 1)
        self.assert_http_route_violations(disk, source, "load")

    # Тест-кейс: Частичный индекс функции, импортов и псевдонима
    # allureid: 2d362991-b0e2-40e6-ac16-0fb4d5e3cc91
    def test_http_partially_staged_route(self) -> None:
        """Тест-кейс: Частичный индекс функции, импортов и псевдонима.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        self.write("app/contracts.py", "from fastapi import Response\nResult = str | Response")
        source = (
            HTTP_FIXTURE
            + "from app.contracts import Result\n\n"
            + HTTP_LOAD.replace("-> Product | Response", "-> Result")
        )
        self.commit_sample(source, HTTP_ROUTES)
        staged = source.replace('"A"', '"B"')
        self.stage_sample(staged, HTTP_ROUTES)
        self.write("app/contracts.py", "Result = str")
        self.write(
            HTTP_ROUTES,
            HTTP_FIXTURE
            + "from fastapi.responses import JSONResponse as Result\n\n"
            + '@router.get("/item", response_model=None)\n'
            + 'def load(request: Request) -> Result:\n    return Result({"ok": True})',
        )
        # When
        changed = self.check_policy("--changed-functions", HTTP_ROUTES)
        indexed = self.check_policy("--index", HTTP_ROUTES)
        disk = self.check_policy(HTTP_ROUTES)
        # Then
        self.assert_http_route_violations(changed, staged, "load")
        self.assert_http_route_violations(indexed, staged, "load")
        self.assert_clean(disk, 1)

    # Тест-кейс: Правка только определения псевдонима
    # allureid: bfa4f9f3-aaf3-4cd9-b5c2-7992b5fb3caa
    def test_http_changed_route_alias_only(self) -> None:
        """Тест-кейс: Правка только определения псевдонима.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        contracts = (
            "from fastapi import Response\n"
            "from fastapi.responses import HTMLResponse, JSONResponse\n"
            "type Result = HTMLResponse | JSONResponse"
        )
        self.write("app/contracts.py", contracts)
        source = (
            HTTP_FIXTURE + "from app.contracts import Result\n\n"
            '@router.get("/item", response_model=None)\ndef load() -> Result:\n    return JSONResponse({})'
        )
        self.commit_sample(source, HTTP_ROUTES)
        self.stage_sample(contracts.replace("| JSONResponse", "| Response"), "app/contracts.py")
        # When
        changed = self.check_policy("--changed-functions", "app")
        indexed = self.check_policy("--index", "app")
        # Then
        self.assert_clean(changed, 1)
        self.assert_http_audit(indexed, source, ("TP003", "-> ^Result"), files=2)

    # Тест-кейс: Правка только импорта результата
    # allureid: 0bc2f452-27a8-49f3-a1a6-81314fed002d
    def test_http_changed_route_import_only(self) -> None:
        """Тест-кейс: Правка только импорта результата.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        source = (
            HTTP_FIXTURE + "from fastapi import Response as Result\n\n"
            '@router.get("/item")\ndef load() -> Result:\n    return JSONResponse({})'
        )
        self.commit_sample(
            source.replace("fastapi import Response as", "fastapi.responses import JSONResponse as"),
            HTTP_ROUTES,
        )
        self.stage_sample(source, HTTP_ROUTES)
        # When
        changed = self.check_policy("--changed-functions", HTTP_ROUTES)
        indexed = self.check_policy("--index", HTTP_ROUTES)
        # Then
        self.assert_clean(changed, 1)
        self.assert_http_audit(indexed, source, ("TP003", "-> ^Result"))

    # Тест-кейс: Неразбираемый исходный снимок HEAD
    # allureid: c1fe7aaa-4c4d-4db5-81e8-687ac4b9ec23
    def test_http_syntax_error_in_route_head(self) -> None:
        """Тест-кейс: Неразбираемый исходный снимок HEAD.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        self.commit_sample("def broken(", HTTP_ROUTES)
        source = HTTP_GIT_FIXTURE + HTTP_LOAD + "\n" + HTTP_NEIGHBOR
        self.stage_sample(source, HTTP_ROUTES)
        # When
        result = self.check_policy("--changed-functions", HTTP_ROUTES)
        # Then
        self.assert_http_route_violations(result, source, "load", "neighbor")

    # Тест-кейс: Неразбираемый файл в индексе при наличии HTTP-нарушений
    # allureid: 288efc08-2ed8-4f4d-b7c8-5332d9da40c4
    def test_http_syntax_error_with_http_violations(self) -> None:
        """Тест-кейс: Неразбираемый файл в индексе при наличии HTTP-нарушений.

        Ожидается результат проверки выбранного снимка согласно кейсу.
        """
        # Given
        self.write("app/broken.py", "def valid() -> None: pass")
        source = HTTP_GIT_FIXTURE + HTTP_LOAD
        self.commit_sample(source, HTTP_ROUTES)
        staged = source.replace('"A"', '"B"')
        self.stage_sample(staged, HTTP_ROUTES)
        self.stage_sample("def broken(", "app/broken.py")
        self.write("app/broken.py", "def valid() -> None: pass")
        # When
        result = self.check_policy("--changed-functions", "app")
        # Then
        self.assert_http_route_violations(result, staged, "load", files=2, broken="app/broken.py")
