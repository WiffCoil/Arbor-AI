import tempfile
import unittest
from pathlib import Path
import torch
from spedicus import SpedicusConfig, SpedicusLM, ByteTokenizer
from spedicus.checkpoint import load_checkpoint, save_checkpoint


class CoreTests(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(123)
        self.cfg = SpedicusConfig(block_size=16, n_layer=2, n_head=2, n_embd=32)
        self.model = SpedicusLM(self.cfg)

    def test_utf8_round_trip(self):
        token = ByteTokenizer()
        self.assertEqual(token.decode(token.encode('hello 🌲')), 'hello 🌲')

    def test_forward_and_backward(self):
        ids = torch.randint(0, 256, (2, 12))
        logits, loss, _ = self.model(ids, ids)
        self.assertEqual(tuple(logits.shape), (2, 12, 256))
        loss.backward()
        self.assertTrue(torch.isfinite(loss))
        self.assertIsNotNone(self.model.token_embedding.weight.grad)

    def test_autoregressive_generation(self):
        ids = torch.tensor([[65, 66]])
        result = self.model.generate(ids, max_new_tokens=4)
        self.assertEqual(tuple(result.shape), (1, 6))
        self.assertEqual(result[0, :2].tolist(), [65, 66])

    def test_checkpoint_and_abliteration(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'arbor.pt'
            save_checkpoint(path, self.model)
            restored = load_checkpoint(path)
            self.assertEqual(restored.config, self.cfg)
            x = torch.tensor([[10, 11, 12]])
            before, _, _ = restored(x)
            restored.set_abliteration(0, torch.randn(self.cfg.n_embd))
            after, _, _ = restored(x)
            self.assertFalse(torch.allclose(before, after))
            restored.clear_abliteration()
            again, _, _ = restored(x)
            self.assertTrue(torch.allclose(before, again))


if __name__ == '__main__':
    unittest.main()
