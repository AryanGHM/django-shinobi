from typing import Generic, TypeVar

__all__ = ["ExpandField"]

T = TypeVar("T")


class ExpandField(Generic[T]):
    """
    Marker type for expanding a relation field to a nested schema.

    When used as a type annotation on a ModelSchema field, it tells the schema
    to use the specified schema class for the relation instead of the default
    primary key type.

    Example::

        class BookSchema(ModelSchema):
            author: ExpandField[AuthorSchema]

            class Meta:
                model = Book
                fields = ["id", "name"]
    """

    pass
