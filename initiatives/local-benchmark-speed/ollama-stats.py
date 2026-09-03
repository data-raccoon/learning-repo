#!/usr/bin/env python3
"""
Ollama Model Statistics Script

Displays all available Ollama models with their name, size, context length,
parameters, and whether they accept image input.
"""

import subprocess
import json
import re


def get_ollama_models():
    """Fetch the list of models from Ollama CLI."""
    try:
        result = subprocess.run(
            ["ollama", "list"],
            capture_output=True,
            text=True,
            encoding='utf-8',
            check=True
        )
        # Parse the text output manually since --json is not supported
        models = []
        lines = result.stdout.strip().split('\n')[1:]  # Skip header line
        for line in lines:
            if not line.strip():
                continue
            parts = line.split()
            if len(parts) >= 4:
                model = {
                    "name": parts[0],
                    "id": parts[1],
                    "size": parts[2],
                    "modified": ' '.join(parts[3:])
                }
                models.append(model)
        return {"models": models}
    except (subprocess.CalledProcessError, FileNotFoundError, UnicodeDecodeError):
        return None


def get_model_details(model_name):
    """Fetch detailed information for a specific model from Ollama."""
    try:
        result = subprocess.run(
            ["ollama", "show", model_name],
            capture_output=True,
            text=True,
            encoding='utf-8',
            check=True
        )
        # Parse the non-JSON output to extract parameters and context length
        output = result.stdout
        if not output:
            return None
            
        details = {
            "parameters": "N/A",
            "context_length": "N/A",
            "image_input": "N/A",
        }
        
        # Extract parameters (e.g., "parameters          11.9B")
        param_match = re.search(r'parameters\s+(\S+)', output)
        if param_match:
            details["parameters"] = param_match.group(1)
        
        # Extract context length (e.g., "context length      262144")
        context_match = re.search(r'context length\s+(\S+)', output)
        if context_match:
            details["context_length"] = context_match.group(1)

        # Multimodal models expose `vision` in the Capabilities section.
        # Keep N/A for older Ollama versions that do not report capabilities.
        capabilities = None
        in_capabilities = False
        for line in output.splitlines():
            stripped_line = line.strip()
            if stripped_line.lower() == "capabilities":
                capabilities = set()
                in_capabilities = True
                continue

            if not in_capabilities:
                continue

            if stripped_line and not line[0].isspace():
                in_capabilities = False
                continue

            if stripped_line:
                capabilities.add(stripped_line.lower())

        if capabilities is not None:
            details["image_input"] = "Yes" if "vision" in capabilities else "No"
        
        return details
    except (subprocess.CalledProcessError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def extract_parameters(model_name):
    """Extract the number of parameters from the model name or details."""
    # Common patterns for parameter counts in model names
    patterns = [
        r'(\d+[bB])',  # e.g., 7b, 14B
        r'(\d+\.\d+[bB])',  # e.g., 3.2b
        r'(\d+)b',  # e.g., 7b
        r'(\d+)B',  # e.g., 7B
    ]
    
    for pattern in patterns:
        match = re.search(pattern, model_name)
        if match:
            return match.group(1).lower()
    
    return "N/A"


def parse_size(size_str):
    """Convert size string (e.g., '7.6 GB') to bytes for consistent handling."""
    size_str = size_str.upper().strip()
    if 'GB' in size_str:
        size = float(size_str.replace('GB', '').strip()) * 1024**3
    elif 'MB' in size_str:
        size = float(size_str.replace('MB', '').strip()) * 1024**2
    elif 'KB' in size_str:
        size = float(size_str.replace('KB', '').strip()) * 1024
    elif 'B' in size_str:
        size = float(size_str.replace('B', '').strip())
    else:
        size = 0
    return int(size)


def format_size(size_bytes):
    """Convert bytes to a human-readable format."""
    if isinstance(size_bytes, str):
        return size_bytes  # Already formatted
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} PB"


def main():
    models = get_ollama_models()
    
    if not models:
        print("Error: Could not fetch Ollama models. Make sure Ollama is installed and running.")
        return
    
    if not models.get("models"):
        print("No models found in Ollama.")
        return
    
    # Print header
    print("\n" + "=" * 100)
    print(f"{'Model Name':<30} | {'Size':<12} | {'Context Length':<15} | {'Parameters':<12} | {'Image Input':<11}")
    print("=" * 100)
    
    for model in models["models"]:
        model_name = model.get("name", "N/A")
        model_size = model.get("size", "N/A")
        
        # Get model details for context length and parameters
        details = get_model_details(model_name)
        context_length = "N/A"
        parameters = "N/A"
        image_input = "N/A"
        
        if details:
            context_length = details.get("context_length", "N/A")
            parameters = details.get("parameters", "N/A")
            image_input = details.get("image_input", "N/A")
        
        # Fallback: Extract parameters from the model name if not found in details
        if parameters == "N/A":
            parameters = extract_parameters(model_name)
        
        # Format size (ensure it includes the unit, e.g., "5.2 GB")
        formatted_size = model_size if 'GB' in model_size or 'MB' in model_size else f"{model_size} GB"
        
        # Format context length (e.g., 131072 -> 131k)
        if context_length != "N/A":
            try:
                ctx = int(context_length)
                if ctx >= 1000:
                    formatted_context = f"{ctx // 1000}k"
                else:
                    formatted_context = str(ctx)
            except ValueError:
                formatted_context = context_length
        else:
            formatted_context = context_length
        
        # Print row
        print(f"{model_name:<30} | {formatted_size:<12} | {formatted_context:<15} | {parameters:<12} | {image_input:<11}")
    
    print("=" * 100)
    print(f"\nTotal models: {len(models['models'])}")


if __name__ == "__main__":
    main()
