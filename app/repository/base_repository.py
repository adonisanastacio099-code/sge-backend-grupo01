"""Repositorio base genérico CrudRepository según Figura 1 (T02.03)."""

from typing import Any, Generic, List, Optional, Type, TypeVar

from sqlalchemy.orm import Session

ModelType = TypeVar("ModelType")


class CrudRepository(Generic[ModelType]):
    """Implementación genérica de operaciones CRUD sobre modelos SQLAlchemy."""

    def __init__(self, model: Type[ModelType]) -> None:
        self.model = model

    def count(self, db: Session) -> int:
        return db.query(self.model).count()

    def delete(self, db: Session, entity: ModelType, commit: bool = True) -> None:
        db.delete(entity)
        if commit:
            db.commit()
        else:
            db.flush()

    def delete_by_id(self, db: Session, entity_id: Any, commit: bool = True) -> bool:
        entity = self.find_by_id(db, entity_id)
        if entity is None:
            return False
        self.delete(db, entity, commit=commit)
        return True

    def exists_by_id(self, db: Session, entity_id: Any) -> bool:
        return self.find_by_id(db, entity_id) is not None

    def find_all(self, db: Session) -> List[ModelType]:
        return db.query(self.model).all()

    def find_by_id(self, db: Session, entity_id: Any) -> Optional[ModelType]:
        return db.get(self.model, entity_id)

    def save(self, db: Session, entity: ModelType, commit: bool = True) -> ModelType:
        db.add(entity)
        if commit:
            db.commit()
            db.refresh(entity)
        else:
            db.flush()
        return entity
