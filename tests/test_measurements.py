"""Encryption must preserve the SQL manifest identity and fail closed."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import shutil
import unittest
from unittest.mock import patch

from test_ingest import criar_planilha, ingest, reader

import measurements
import orquestrar


class EncryptedWorkbookTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = criar_planilha(self.root / "MED 01.xlsx")
        self.encrypted = self.root / "MED 01.xlsx.enc"
        self.key = self.root / "measurement.key"
        setting = patch.dict(os.environ, {"DATABUILD_MEASUREMENT_KEY_FILE": str(self.key)})
        setting.start()
        self.addCleanup(setting.stop)
        measurements.generate_key()
        measurements.seal(self.source, self.encrypted)

    def test_ingestion_and_manifest_use_original_bytes(self):
        plain = ingest.extrair(self.source)
        sealed = ingest.extrair(self.encrypted)
        self.assertEqual((plain.sha256, plain.tamanho, plain.rotulo, plain.estruturado),
                         (sealed.sha256, sealed.tamanho, sealed.rotulo, sealed.estruturado))
        self.assertEqual([a.hash_conteudo for a in plain.abas], [a.hash_conteudo for a in sealed.abas])
        self.assertFalse(self.encrypted.read_bytes().startswith(b"PK"))
        self.source.unlink()
        self.assertEqual(reader.med_files(self.root), [self.encrypted])
        resumo, novas = orquestrar.planejar([(self.encrypted, measurements.sha256(self.encrypted))],
                                           [("MED 01", plain.sha256)], selada=True)
        self.assertEqual(resumo["duplicadas"], 1)
        self.assertEqual(novas, [])
        self.assertTrue(ingest.simular([self.encrypted])["ok"])

    def test_missing_key_wrong_key_tampering_and_name_are_rejected(self):
        original_key = self.key.read_bytes()
        self.key.unlink()
        with self.assertRaises(measurements.MeasurementError):
            measurements.read(self.encrypted)
        measurements.generate_key()
        with self.assertRaises(measurements.MeasurementError):
            measurements.read(self.encrypted)
        self.key.write_bytes(original_key)
        renamed = self.root / "MED 02.xlsx.enc"
        shutil.copyfile(self.encrypted, renamed)
        with self.assertRaises(measurements.MeasurementError):
            measurements.read(renamed)
        data = bytearray(self.encrypted.read_bytes())
        data[-1] ^= 1
        self.encrypted.write_bytes(data)
        with self.assertRaises(measurements.MeasurementError):
            measurements.read(self.encrypted)

    def test_retry_keeps_existing_key_and_ciphertext(self):
        original = self.encrypted.read_bytes()
        key = self.key.read_bytes()
        with self.assertRaises(FileExistsError):
            measurements.generate_key()
        with self.assertRaises(FileExistsError):
            measurements.seal(self.source, self.encrypted)
        self.assertEqual(self.key.read_bytes(), key)
        self.assertEqual(self.encrypted.read_bytes(), original)
