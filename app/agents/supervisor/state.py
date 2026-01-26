class ReadmeAgentState(TypedDict):
    """State for the README agent."""
    task_id: str
    repository_name: str
    
    # Context
    file_structure: Dict[str, Any]
    key_files: Dict[str, str]  # package.json, requirements.txt, etc.
    existing_readme: Optional[str]
    
    # Generation
    sections: List[Dict[str, str]]
    draft_content: str
    final_content: str
    
    # Metadata
    model_used: str
    tokens_used: int
