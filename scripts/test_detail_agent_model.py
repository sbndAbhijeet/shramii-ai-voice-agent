"""Optional live Groq smoke test; makes no booking or database changes."""

from backend.agents.detail_agent import extract_with_model


def main() -> None:
    replies = (
        "My AC is not cooling. Landmark is the bus stop. I prefer 10 to 12.",
        "मेरा एसी ठंडा नहीं कर रहा। पास में बस स्टॉप है। सुबह 10 से 12 बजे ठीक रहेगा।",
    )
    for reply in replies:
        extraction = extract_with_model({"latest_customer_input": reply, "conversation_history": []})
        print(extraction.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
