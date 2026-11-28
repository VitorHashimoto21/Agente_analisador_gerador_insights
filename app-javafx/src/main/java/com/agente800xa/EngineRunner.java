package com.agente800xa;

import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;

/** Executa o motor Python (python -m agente800xa analyze --input arquivos...) e repassa o log linha a linha. */
public final class EngineRunner {
    private EngineRunner() {}

    public static String pythonCommand() {
        String env = System.getenv("AGENTE_PYTHON");
        if (env != null && !env.isBlank()) return env;
        return System.getProperty("os.name", "").toLowerCase().contains("win") ? "python" : "python3";
    }

    /** @return código de saída do processo */
    public static int analyze(File root, List<File> inputs, boolean retrain, Consumer<String> log) throws Exception {
        File engine = new File(root, "engine");
        File out = new File(root, "output");
        List<String> cmd = new ArrayList<>(List.of(pythonCommand(), "-m", "agente800xa", "analyze", "--input"));
        for (File f : inputs) cmd.add(f.getAbsolutePath());
        cmd.addAll(List.of("--out", out.getAbsolutePath()));
        if (retrain) cmd.add("--retrain");
        ProcessBuilder pb = new ProcessBuilder(cmd).directory(engine).redirectErrorStream(true);
        pb.environment().put("PYTHONIOENCODING", "utf-8");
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
