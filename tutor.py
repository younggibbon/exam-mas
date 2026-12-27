"""Choose between two teaching strategies by conditional next-token probability."""
MODEL = "HuggingFaceTB/SmolLM2-360M-Instruct"


class Tutor:
    def __init__(self):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.torch = torch
        torch.set_num_threads(4)
        # Prefer the local cache so demonstrations also work without Wi-Fi.
        try:
            self.tokenizer = AutoTokenizer.from_pretrained(MODEL, local_files_only=True)
            self.net = AutoModelForCausalLM.from_pretrained(MODEL, local_files_only=True).eval()
        except OSError:
            self.tokenizer = AutoTokenizer.from_pretrained(MODEL)
            self.net = AutoModelForCausalLM.from_pretrained(MODEL).eval()

    def choose(self, report):
        prompt = (
            "You tutor a statistics student. Choose the most useful hint for this mistake. "
            "Reply with A or B only.\n" + report["context"] +
            f'\nStudent answer: {report["answer"]}. Correct answer: {report["target"]}.'
            f'\nA: {report["strategies"][0]}\nB: {report["strategies"][1]}\nBest hint:')
        tok = self.tokenizer
        chat = tok.apply_chat_template([dict(role="user", content=prompt)],
                                       tokenize=False, add_generation_prompt=True)
        ids = tok(chat, return_tensors="pt", add_special_tokens=False)
        labels = [tok.encode(x, add_special_tokens=False)[0] for x in "AB"]
        with self.torch.inference_mode():
            logits = self.net(**ids).logits[0, -1, labels]
            probs = logits.float().softmax(dim=0).tolist()
        choice = int(probs[1] > probs[0])
        return choice, dict(model=MODEL, prompt=prompt, probabilities=probs, choice="AB"[choice])
