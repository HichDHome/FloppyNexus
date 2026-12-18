// =====================================================================
//  lance-silencieux.cs — lanceur silencieux universel de Ziskbit
//
//  Remplace les wrappers .vbs (VBScript est déprécié par Microsoft :
//  désactivé par défaut vers 2027). Un seul exécutable natif, sans
//  dépendance, compilable avec le compilateur C# inclus dans Windows :
//    %WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe
//        /nologo /target:winexe /optimize+ lance-silencieux.cs
//
//  Usage : lance-silencieux.exe <cible> [arguments...]
//    - cible .py  -> pythonw.exe (python détecté automatiquement),
//                    sans fenêtre, sans attendre.
//    - cible .ps1 -> powershell.exe -STA -NoProfile -ExecutionPolicy
//                    Bypass -File <cible> [args], sans fenêtre.
//    - cible .vbs -> wscript.exe (compatibilité), sans fenêtre.
//    - autre      -> exécuté directement, fenêtre masquée si possible.
//
//  Toutes les erreurs sont écrites dans %TEMP%\lance-silencieux.log.
//  Astuce de diagnostic : variable d'environnement ZISKBIT_SHOW=1 pour
//  voir les fenêtres (dépannage uniquement).
// =====================================================================
using System;
using System.Diagnostics;
using System.IO;
using Microsoft.Win32;

namespace Ziskbit
{
    internal static class LanceSilencieux
    {
        private static void Journal(string message)
        {
            try
            {
                string log = Path.Combine(Path.GetTempPath(), "lance-silencieux.log");
                File.AppendAllText(log,
                    DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " " + message + Environment.NewLine);
            }
            catch { /* le journal ne doit jamais faire échouer le lancement */ }
        }

        private static bool FichierExiste(string chemin)
        {
            return !string.IsNullOrEmpty(chemin) && File.Exists(chemin);
        }

        // Même ordre de recherche que les anciens .vbs : runtime embarqué,
        // Python 3.12 installé par l'utilisateur, registre PythonCore, PATH.
        private static string TrouverPythonw(string dossierCible)
        {
            string[] candidats = new string[]
            {
                Path.Combine(dossierCible, "runtime\\Python\\pythonw.exe"),
                @"C:\Ziskbit\runtime\Python\pythonw.exe",
                Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "Programs\\Python\\Python312\\pythonw.exe")
            };
            foreach (string candidat in candidats)
            {
                if (FichierExiste(candidat)) return candidat;
            }
            try
            {
                object inscrit = Registry.CurrentUser.OpenSubKey(
                    "Software\\Python\\PythonCore\\3.12\\InstallPath");
                if (inscrit != null)
                {
                    string dossier = (string)((RegistryKey)inscrit).GetValue("");
                    if (!string.IsNullOrEmpty(dossier))
                    {
                        string candidat = Path.Combine(dossier, "pythonw.exe");
                        if (FichierExiste(candidat)) return candidat;
                    }
                }
            }
            catch { }
            return "pythonw.exe"; // résolu via le PATH
        }

        private static string Citer(string texte)
        {
            return "\"" + texte + "\"";
        }

        private static int Main(string[] arguments)
        {
            if (arguments == null || arguments.Length == 0)
            {
                Journal("ERREUR : aucune cible fournie.");
                return 1;
            }

            string cible = arguments[0];
            if (!Path.IsPathRooted(cible))
            {
                cible = Path.GetFullPath(Path.Combine(
                    Directory.GetCurrentDirectory(), cible));
            }

            if (!File.Exists(cible))
            {
                Journal("ERREUR : cible introuvable : " + cible);
                return 1;
            }

            string restants = "";
            for (int i = 1; i < arguments.Length; i++)
            {
                restants += (restants == "" ? "" : " ") + Citer(arguments[i]);
            }

            string dossierCible = Path.GetDirectoryName(cible);
            string programme;
            string parametres;

            string extension = Path.GetExtension(cible).ToLowerInvariant();
            if (extension == ".py")
            {
                string pythonw = TrouverPythonw(dossierCible);
                programme = pythonw;
                parametres = Citer(cible) + (restants == "" ? "" : " " + restants);
            }
            else if (extension == ".ps1")
            {
                programme = Environment.ExpandEnvironmentVariables(
                    "%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe");
                if (!File.Exists(programme)) programme = "powershell.exe";
                parametres = "-STA -NoProfile -ExecutionPolicy Bypass -File " +
                    Citer(cible) + (restants == "" ? "" : " " + restants);
            }
            else if (extension == ".vbs")
            {
                programme = Environment.ExpandEnvironmentVariables(
                    "%SystemRoot%\\System32\\wscript.exe");
                parametres = Citer(cible) + (restants == "" ? "" : " " + restants);
            }
            else
            {
                programme = cible;
                parametres = restants;
            }

            bool visible = Environment.GetEnvironmentVariable("ZISKBIT_SHOW") == "1";
            try
            {
                ProcessStartInfo lancement = new ProcessStartInfo();
                lancement.FileName = programme;
                lancement.Arguments = parametres;
                lancement.UseShellExecute = true;
                lancement.WindowStyle = visible
                    ? ProcessWindowStyle.Normal
                    : ProcessWindowStyle.Hidden;
                Process.Start(lancement);
                Journal("Lancé : " + programme + " " + parametres);
                return 0;
            }
            catch (Exception erreur)
            {
                Journal("ERREUR au lancement de " + programme + " " + parametres +
                        " : " + erreur.Message);
                return 1;
            }
        }
    }
}
