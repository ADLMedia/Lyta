// Lyta - secili plakalari Tekla'nin kendi motoruyla DSTV (.nc1) yapip Lyta'da acar.
// Lyta tarafindan kurulur. Tekla 19.0 - 2026 ve sonrasi icin C# 3 sozdizimiyle yazilmistir.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using System.Windows.Forms;
using Tekla.Structures.Model;
using Tekla.Structures.Model.Operations;

namespace Tekla.Technology.Akit.UserScript
{
    public class Script
    {
        // Duz saclar ilk, L ve diger profiller ikinci ayarla cikar.
        private static readonly string[] Settings = new string[] { "DSTV for plates", "DSTV for profiles" };

        private const string Report = "-- Lyta_Adet.lyta";

        public static void Run(Tekla.Technology.Akit.IScript akit)
        {
            try
            {
                Export();
            }
            catch (Exception ex)
            {
                Warn(T("\u0130\u015flem yap\u0131lamad\u0131:", "The export failed:") + "\n" + ex.Message);
            }
        }

        private static void Export()
        {
            Model model = new Model();
            if (!model.GetConnectionStatus())
            {
                Warn(T("Tekla modeline ba\u011flan\u0131lamad\u0131.", "Could not connect to the Tekla model."));
                return;
            }

            // Dosya adi bicimiyle poz -> poz
            Dictionary<string, string> marks = new Dictionary<string, string>();
            ModelObjectEnumerator selected = new Tekla.Structures.Model.UI.ModelObjectSelector().GetSelectedObjects();
            Dictionary<string, bool> profiles = new Dictionary<string, bool>();
            List<string> stale = new List<string>();
            while (selected.MoveNext())
            {
                Part part = selected.Current as Part;
                if (part == null) continue;
                string mark = "";
                part.GetReportProperty("PART_POS", ref mark);
                marks[Key(mark)] = mark;
                string profile = "";
                part.GetReportProperty("PROFILE", ref profile);
                profiles[profile.Trim()] = true;
                if (!Operation.IsNumberingUpToDate(part) && !stale.Contains(mark)) stale.Add(mark);
            }
            if (marks.Count == 0)
            {
                Warn(T("\u00d6nce plakalar\u0131 se\u00e7in.", "Select the plates first."));
                return;
            }
            if (stale.Count == 0) FindStale(model, profiles, stale);
            if (stale.Count > 0)
            {
                Warn(T("\u015eu pozlar\u0131n numaralamas\u0131 g\u00fcncel de\u011fil. Adetler eksik \u00e7\u0131kabilece\u011fi i\u00e7in i\u015flem yap\u0131lmad\u0131. Numaralamay\u0131 \u00e7al\u0131\u015ft\u0131r\u0131p tekrar deneyin:",
                       "Numbering is not up to date for these marks. Nothing was exported because quantities could be too low. Run numbering and try again:")
                     + "\n" + string.Join(", ", stale.ToArray()));
                return;
            }

            string root = Path.Combine(model.GetInfo().ModelPath, "Lyta");
            string stamp = DateTime.Now.ToString("yyyy-MM-dd_HHmmss", CultureInfo.InvariantCulture);
            string folder = Path.Combine(root, stamp);
            Directory.CreateDirectory(folder);

            // Donus degeri kullanilmaz: secimde ayara uymayan parca varsa Tekla false dondurur.
            foreach (string setting in Settings) Operation.CreateNCFilesFromSelected(setting, folder + "\\");

            string[] files = Directory.GetFiles(folder, "*.nc1");
            if (files.Length == 0)
            {
                try { Directory.Delete(folder); } catch (IOException) { }
                Warn(T("DSTV dosyas\u0131 olu\u015fmad\u0131. Tekla'n\u0131n NC ayarlar\u0131nda \u015fu sat\u0131rlar bulunmal\u0131:",
                       "No DSTV file was created. These NC settings must exist in Tekla:")
                     + "\n" + string.Join("\n", Settings));
                return;
            }

            foreach (string file in files) marks.Remove(Key(Path.GetFileNameWithoutExtension(file)));
            if (marks.Count > 0)
            {
                Warn(T("\u015eu pozlar i\u00e7in DSTV dosyas\u0131 olu\u015fmad\u0131:", "No DSTV file was created for these marks:")
                     + "\n" + string.Join(", ", new List<string>(marks.Values).ToArray()));
            }

            // .lyta dosyasini Lyta acar ve bulundugu klasoru yukler
            string link = Path.Combine(folder, "Lyta.lyta");
            File.WriteAllText(link, "LYTA|FOLDER|END\r\n", Encoding.ASCII);
            try
            {
                ProcessStartInfo info = new ProcessStartInfo(link);
                info.UseShellExecute = true;
                Process.Start(info);
            }
            catch (Exception)
            {
                Warn(T("Dosyalar haz\u0131r, ama Lyta a\u00e7\u0131lamad\u0131. Lyta'y\u0131 bir kez a\u00e7\u0131p Ayarlar > Tekla'dan dosya ba\u011flant\u0131s\u0131n\u0131 kurun.",
                       "The files are ready, but Lyta could not be opened. Open Lyta once and enable the file association in Settings > Tekla.")
                     + "\n" + folder);
            }
        }

        // Modelde secilenlerle ayni profilden, numarasi guncel olmayan parcalari bulur.
        // Once Tekla raporu denenir (hizli); rapor calismazsa model parca parca taranir.
        private static void FindStale(Model model, Dictionary<string, bool> profiles, List<string> stale)
        {
            string report = Path.Combine(Path.GetTempPath(), "Lyta_" + Guid.NewGuid().ToString("N") + ".txt");
            try
            {
                // Sablon yuklenemezse Tekla yine true dondurur; dosyanin varligina bakilir.
                Operation.CreateReportFromAll(Report, report, "", "", "");
                if (File.Exists(report))
                {
                    foreach (string line in File.ReadAllLines(report, Encoding.Default))
                    {
                        string[] cells = line.Split('|');
                        if (cells.Length >= 4 && cells[0] == "P") AddIfStale(cells[1].Trim(), cells[2].Trim(), profiles, stale);
                    }
                    return;
                }
            }
            finally
            {
                File.Delete(report);
            }

            ModelObjectEnumerator parts = model.GetModelObjectSelector().GetAllObjectsWithType(new Type[] { typeof(Part) });
            while (parts.MoveNext())
            {
                Part part = parts.Current as Part;
                if (part == null) continue;
                string profile = "";
                part.GetReportProperty("PROFILE", ref profile);
                if (!profiles.ContainsKey(profile.Trim())) continue;
                string mark = "";
                part.GetReportProperty("PART_POS", ref mark);
                AddIfStale(mark.Trim(), profile.Trim(), profiles, stale);
            }
        }

        private static void AddIfStale(string mark, string profile, Dictionary<string, bool> profiles, List<string> stale)
        {
            if (mark.EndsWith("(?)") && profiles.ContainsKey(profile) && !stale.Contains(mark)) stale.Add(mark);
        }

        private static string Key(string mark)
        {
            StringBuilder key = new StringBuilder();
            foreach (char c in mark) key.Append(char.IsLetterOrDigit(c) ? char.ToUpperInvariant(c) : '_');
            return key.ToString();
        }

        private static string T(string tr, string en)
        {
            return CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "tr" ? tr : en;
        }

        private static void Warn(string text)
        {
            MessageBox.Show(text, "Lyta", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }
}
