from typing import List, Optional

from django.db import models

from ninja import ExpandField, ExpandSchema, ModelSchema, Query, Router
from ninja.testing import TestClient


def test_expand_field_converts_to_optional():
    """
    Step 1: The factory should convert ExpandField[T] to Optional[T] = None
    and store _expand_fields metadata on the schema class.
    """

    class Author(models.Model):
        name = models.CharField(max_length=100)

        class Meta:
            app_label = "tests_expand"

    class Book(models.Model):
        name = models.CharField(max_length=100)
        author = models.ForeignKey(Author, on_delete=models.CASCADE)

        class Meta:
            app_label = "tests_expand"

    class AuthorSchema(ModelSchema):
        class Meta:
            model = Author
            fields = "__all__"

    class BookSchema(ModelSchema):
        author: ExpandField[AuthorSchema]

        class Meta:
            model = Book
            fields = ["id", "name"]

    # The field should be Optional[AuthorSchema] = None
    field_info = BookSchema.model_fields["author"]
    assert field_info.annotation == Optional[AuthorSchema]
    assert field_info.default is None

    # JSON schema should show author as an optional $ref to AuthorSchema
    schema = BookSchema.json_schema()
    assert "author" in schema["properties"]
    author_field = schema["properties"]["author"]
    # Optional[AuthorSchema] produces anyOf: [{$ref}, {type: null}]
    assert "anyOf" in author_field or "$ref" in author_field
    assert "AuthorSchema" in str(author_field["anyOf"][0]["$ref"])

    # _expand_fields should be stored on the schema class
    assert hasattr(BookSchema, "_expand_fields")
    assert BookSchema._expand_fields == {"author": AuthorSchema}


def test_expand_field_inheritance():
    """
    ExpandField metadata should be inherited by subclasses.
    """

    class Author(models.Model):
        name = models.CharField(max_length=100)

        class Meta:
            app_label = "tests_expand"

    class Book(models.Model):
        name = models.CharField(max_length=100)
        author = models.ForeignKey(Author, on_delete=models.CASCADE)

        class Meta:
            app_label = "tests_expand"

    class AuthorSchema(ModelSchema):
        class Meta:
            model = Author
            fields = "__all__"

    class BookSchema(ModelSchema):
        author: ExpandField[AuthorSchema]

        class Meta:
            model = Book
            fields = ["id", "name"]

    # A subclass should inherit _expand_fields
    class DetailedBookSchema(BookSchema):
        class Meta:
            model = Book
            fields = "__all__"

    assert hasattr(DetailedBookSchema, "_expand_fields")
    # Subclass may have merged or inherited expand_fields
    assert "author" in DetailedBookSchema._expand_fields
    assert DetailedBookSchema._expand_fields["author"] is AuthorSchema


def test_expand_schema_injects_request_expand_fields():
    """
    Step 2: ExpandSchema should parse ?expand=field1,field2 query params
    and inject request._expand_fields as a set of field names.
    """

    router = Router()

    @router.get("/expand-test")
    def expand_test(request, expand: ExpandSchema = Query(None)):
        return {
            "expand_fields": sorted(getattr(request, "_expand_fields", set())),
        }

    client = TestClient(router)

    # No expand param → empty set
    response = client.get("/expand-test")
    assert response.status_code == 200
    assert response.json() == {"expand_fields": []}

    # Single field
    response = client.get("/expand-test?expand=author")
    assert response.status_code == 200
    assert response.json() == {"expand_fields": ["author"]}

    # Multiple fields
    response = client.get("/expand-test?expand=author,publisher")
    assert response.status_code == 200
    assert response.json() == {"expand_fields": ["author", "publisher"]}

    # Empty expand param → empty set
    response = client.get("/expand-test?expand=")
    assert response.status_code == 200
    assert response.json() == {"expand_fields": []}


def test_expand_field_end_to_end():
    """
    Step 3: Full API path test.
    - Without ?expand=author → author is excluded from output
    - With ?expand=author → author is fully serialized
    """

    class Author(models.Model):
        name = models.CharField(max_length=100)

        class Meta:
            app_label = "tests_expand"

    class Book(models.Model):
        name = models.CharField(max_length=100)
        author = models.ForeignKey(Author, on_delete=models.CASCADE)

        class Meta:
            app_label = "tests_expand"

    class AuthorSchema(ModelSchema):
        class Meta:
            model = Author
            fields = "__all__"

    class BookSchema(ModelSchema):
        author: ExpandField[AuthorSchema]

        class Meta:
            model = Book
            fields = ["id", "name"]

    router = Router()

    @router.get("/books", response=List[BookSchema], exclude_none=True)
    def list_books(request, expand: ExpandSchema = Query(None)):
        # Use simple objects instead of Mock - avoids callable() issue in DjangoGetter
        class FakeAuthor:
            pass

        class FakeBook:
            pass

        author = FakeAuthor()
        author.id = 1
        author.name = "J.R.R. Tolkien"

        book1 = FakeBook()
        book1.id = 1
        book1.name = "The Hobbit"
        book1.author_id = 1
        book1.author = author

        book2 = FakeBook()
        book2.id = 2
        book2.name = "The Silmarillion"
        book2.author_id = 1
        book2.author = author

        return [book1, book2]

    client = TestClient(router)

    # Without expand — author should be excluded
    response = client.get("/books")
    assert response.status_code == 200, response.content
    data = response.json()
    assert len(data) == 2
    assert data[0] == {"id": 1, "name": "The Hobbit"}
    assert data[1] == {"id": 2, "name": "The Silmarillion"}
    assert "author" not in data[0]

    # With expand=author — author should be fully serialized
    response = client.get("/books?expand=author")
    assert response.status_code == 200, response.content
    data = response.json()
    assert len(data) == 2
    assert data[0] == {
        "id": 1,
        "name": "The Hobbit",
        "author": {"id": 1, "name": "J.R.R. Tolkien"},
    }
    assert data[1] == {
        "id": 2,
        "name": "The Silmarillion",
        "author": {"id": 1, "name": "J.R.R. Tolkien"},
    }
