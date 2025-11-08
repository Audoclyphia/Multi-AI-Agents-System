from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()

class Project(Base):
    __tablename__ = 'projects'
    
    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False, unique=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    nodes = relationship("Node", back_populates="project", cascade="all, delete-orphan")

class Node(Base):
    __tablename__ = 'nodes'
    
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey('projects.id', ondelete='CASCADE'), nullable=False)
    parent_id = Column(Integer, ForeignKey('nodes.id', ondelete='CASCADE'), nullable=True)
    value = Column(Text, nullable=False)
    type = Column(String(100))
    analysis = Column(Text)
    content = Column(Text)
    
    project = relationship("Project", back_populates="nodes")
    parent = relationship("Node", remote_side=[id], backref="children")
    chunks = relationship("Chunk", back_populates="node", cascade="all, delete-orphan")

class Chunk(Base):
    __tablename__ = 'chunks'
    
    id = Column(Integer, primary_key=True)
    node_id = Column(Integer, ForeignKey('nodes.id', ondelete='CASCADE'), nullable=False)
    name = Column(String(255))
    type = Column(String(100))
    description = Column(Text)
    
    node = relationship("Node", back_populates="chunks")