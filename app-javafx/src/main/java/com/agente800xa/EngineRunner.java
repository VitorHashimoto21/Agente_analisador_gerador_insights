package com.agente800xa;

import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;

/** Executa o motor Python (python -m agente800xa ...) e repassa o log linha a linha. */
public final class EngineRunner {
    private EngineRunner() {}

    public static String pythonCommand() {
        String env = System.getenv("AGENTE_PYTHON");
        if (env != null && !env.isBlank()) return env;
        return System.getProperty("os.name", "").toLowerCase().contains("win") ? "python" : "python3";
    }

    /**
     * Guarda os arquivos enviados na biblioteca (sem sobrescrever) e analisa tudo o que está nela.
     * Com {@code add} vazio, só reanalisa a biblioteca.
     * @return código de saída do processo
     */
    public static int analyze(File root, List<File> add, boolean retrain, Consumer<String> log) throws Exception {
        List<String> cmd = new ArrayList<>(List.of(pythonCommand(), "-m", "agente800xa", "analyze",
                "--library", library(root).getAbsolutePath(), "--out", new File(root, "output").getAbsolutePath()));
        if (!add.isEmpty()) {
            cmd.add("--add");
            for (File f : add) cmd.add(f.getAbsolutePath());
        }
        if (retrain) cmd.add("--retrain");
        return run(root, cmd, log);
    }

    public static int clear(File root, Consumer<String> log) throws Exception {
        return run(root, List.of(pythonCommand(), "-m", "agente800xa", "clear", "--library", library(root).getAbsolutePath()), log);
    }

    public static File library(File root) { return new File(root, "biblioteca"); }

    /** Registra o feedback do usuário na memória do agente (conhecimento/feedback.jsonl). */
    public static int feedback(File root, String client, String cause, String rating, String comment, String text) throws Exception {
        return run(root, List.of(pythonCommand(), "-m", "agente800xa", "feedback", "--client", client, "--cause", cause,
                "--rating", rating, "--comment", comment == null ? "" : comment, "--text", text == null ? "" : text), l -> {});
    }

    private static int run(File root, List<String> cmd, Consumer<String> log) throws Exception {
        ProcessBuilder pb = new ProcessBuilder(cmd).directory(new File(root, "engine")).redirectErrorStream(true);
        pb.environment().put("PYTHONIOENCODING", "utf-8");
        pb.environment().put("PYTHONWARNINGS", "ignore");
        Process p = pb.start();
        try (BufferedReader r = new BufferedReader(new InputStreamReader(p.getInputStream(), StandardCharsets.UTF_8))) {
            String line;
            while ((line = r.readLine()) != null) {
                if (!line.contains("Warning") && !line.contains("warnings.warn")) log.accept(line);
            }
        }
        return p.waitFor();
    }
}
