# API Documentation Agent Configuration

The API Agent configuration allows customization of how API documentation is synthesized and formatted. It supports the following properties:

### 1. `output_format` (Output Formalism)
*   **Options:** `openapi_yaml`, `openapi_json`, `markdown`
*   **Description:** Defines the target format for the exported API documentation. (*Note: The current primary default implementation favors `openapi_yaml` to seamlessly maintain the OpenAPI standard.*)