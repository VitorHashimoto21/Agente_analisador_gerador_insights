package com.agente800xa;

import static com.agente800xa.Json.*;

import java.awt.image.BufferedImage;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BiFunction;
import java.util.function.Consumer;

import javafx.application.Application;
import javafx.application.Platform;
import javafx.concurrent.Task;
import javafx.geometry.Insets;
import javafx.geometry.Pos;
import javafx.scene.Node;
import javafx.scene.Scene;
import javafx.scene.SnapshotParameters;
import javafx.scene.control.Button;
import javafx.scene.control.ComboBox;
import javafx.scene.control.Label;
import javafx.scene.control.ProgressIndicator;
import javafx.scene.control.ScrollPane;
import javafx.scene.control.TextArea;
import javafx.scene.control.ToggleButton;
import javafx.scene.control.ToggleGroup;
import javafx.scene.image.PixelReader;
import javafx.scene.image.WritableImage;
import javafx.scene.input.TransferMode;
import javafx.scene.layout.BorderPane;
import javafx.scene.layout.HBox;
import javafx.scene.layout.Priority;
import javafx.scene.layout.Region;
import javafx.scene.layout.VBox;
import javafx.stage.FileChooser;
import javafx.stage.Stage;

/**
 * Agente 800xA – Insights.
 *
 * O app abre vazio. O usuário envia o Excel (dados) e o Word (contexto) de cada coleta pelo botão ou arrastando
 * para a janela. Os arquivos vão para a biblioteca (sem sobrescrever) e o motor faz: análise preditiva -> insights
 * -> dashboard -> roadmap.
 *
 * Execução: mvn javafx:run (na pasta app-javafx). A raiz do projeto é detectada automaticamente
 * (ou -Dagente.root=/caminho). Modo de captura de telas: --snapshot <pasta> (usa output/ existente).
 */
public class App extends Application {
    private static final Map<String, String> PAGES = new LinkedHashMap<>();
    static {
        PAGES.put("visao_geral", "Visão geral");
        PAGES.put("saude", "Saúde do sistema");
        PAGES.put("riscos", "Riscos");
        PAGES.put("atualizacoes", "Atualizações");
        PAGES.put("manutencao", "Manutenção");
        PAGES.put("roadmap", "Roadmap de ações");
        PAGES.put("arquivos", "Arquivos e contexto");
    }

    private File root;
    private final BorderPane shell = new BorderPane();
    private final ScrollPane content = new ScrollPane();
    private final ComboBox<String> clientBox = new ComboBox<>();
    private final Label collectedLabel = new Label();
    private final Label status = new Label();
    private final ToggleGroup nav = new ToggleGroup();
    private final Map<String, ToggleButton> navButtons = new LinkedHashMap<>();
    private final Button retrainBtn = new Button("Reanalisar e retreinar");
    private Node sideNav;
    private Map<String, Object> analysis;
    private String currentPage = "visao_geral";
    private List<File> lastInputs = new ArrayList<>();
    private boolean busy = false;
    private Object indexJson;
    private static final String[] STEPS = {"Recebendo os arquivos", "Análise preditiva", "Gerando insights", "Montando o dashboard", "Roadmap de ações"};

    public static void main(String[] args) { launch(args); }

    static File findRoot() {
        String prop = System.getProperty("agente.root");
        if (prop != null) return new File(prop);
        File cwd = new File(System.getProperty("user.dir")).getAbsoluteFile();
        for (File f = cwd; f != null; f = f.getParentFile())
            if (new File(f, "engine").isDirectory() && new File(f, "app-javafx").isDirectory()) return f;
        return cwd;
    }

    @Override
    public void start(Stage stage) throws Exception {
        root = findRoot();
        Ui.feedback = (cause, rating, comment, text) -> {
            String client = analysis == null ? "" : str(analysis, "client");
            Thread th = new Thread(() -> {
                try { EngineRunner.feedback(root, client, cause, rating, comment, text); }
                catch (Exception ex) { Platform.runLater(() -> status.setText("Não foi possível salvar o feedback: " + ex.getMessage())); }
            }, "feedback");
            th.setDaemon(true);
            th.start();
        };
        List<String> raw = getParameters().getRaw();
        int snap = raw.indexOf("--snapshot");
        shell.setTop(topBar());
        sideNav = sideNav();
        content.setFitToWidth(true);
        content.getStyleClass().add("content");
        shell.setCenter(content);
        enableDragAndDrop();
        Scene scene = new Scene(shell, 1360, 860);
        scene.getStylesheets().add(getClass().getResource("/com/agente800xa/app.css").toExternalForm());
        stage.setTitle("Agente 800xA – Insights");
        stage.setScene(scene);
        if (snap >= 0) {
            loadIndex();
            snapshotAll(stage, scene, new File(raw.get(snap + 1)));
            return;
        }
        showWelcome();
        stage.show();
    }

    // ---------------- layout ----------------
    private Node topBar() {
        Label title = new Label("Agente 800xA");
        title.getStyleClass().add("app-title");
        Label sub = new Label("Insights de KPIs ABB System 800xA");
        sub.getStyleClass().add("app-sub");
        VBox brand = new VBox(0, title, sub);
        clientBox.setOnAction(e -> { if (clientBox.getValue() != null) loadClient(clientBox.getValue()); });
        clientBox.setPrefWidth(180);
        clientBox.setPromptText("—");
        Button importBtn = new Button("Enviar arquivos…");
        importBtn.getStyleClass().add("primary");
        importBtn.setOnAction(e -> chooseFiles());
        retrainBtn.setText("Reanalisar");
        retrainBtn.setOnAction(e -> runEngine(List.of(), false));
        retrainBtn.setDisable(libraryCount() == 0);
        Button aiBtn = new Button("IA generativa…");
        aiBtn.setOnAction(e -> aiSettings());
        Region sp = new Region();
        HBox.setHgrow(sp, Priority.ALWAYS);
        Label cl = new Label("Cliente:");
        HBox bar = new HBox(12, brand, sp, status, collectedLabel, cl, clientBox, importBtn, retrainBtn, aiBtn);
        bar.setAlignment(Pos.CENTER_LEFT);
        bar.setPadding(new Insets(10, 18, 10, 18));
        bar.getStyleClass().add("top-bar");
        collectedLabel.getStyleClass().add("muted-light");
        status.getStyleClass().add("muted-light");
        status.setMaxWidth(420);
        return bar;
    }

    private Node sideNav() {
        VBox v = new VBox(4);
        v.setPadding(new Insets(16, 10, 16, 10));
        v.getStyleClass().add("side-nav");
        int n = 1;
        for (Map.Entry<String, String> e : PAGES.entrySet()) {
            ToggleButton b = new ToggleButton(n++ + "  " + e.getValue());
            b.setToggleGroup(nav);
            b.setMaxWidth(Double.MAX_VALUE);
            b.getStyleClass().add("nav-button");
            b.setOnAction(x -> { if (!b.isSelected()) b.setSelected(true); showPage(e.getKey()); });
            navButtons.put(e.getKey(), b);
            v.getChildren().add(b);
        }
        navButtons.get("visao_geral").setSelected(true);
        v.setPrefWidth(230);
        return v;
    }

    /** Tela inicial: nada analisado ainda. */
    private void showWelcome() {
        analysis = null;
        shell.setLeft(null);
        clientBox.getItems().clear();
        collectedLabel.setText("");
        Label h = Ui.h1("Envie os arquivos da coleta (fingerprint) para começar");
        Label t = Ui.text("Selecione o Excel com os dados (.xlsx “todos os KPIs”) e o Word com o contexto (.docx “Performance Detailed”) "
                + "exportados do MCS Analyzer, ou arraste os arquivos para esta janela. O agente faz a análise preditiva, gera os insights, "
                + "monta o dashboard e o roadmap de ações de cada cliente.");
        t.setMaxWidth(640);
        Label tip = Ui.muted("Dica: envie mais de uma coleta do mesmo cliente (datas diferentes) para ver a tendência entre avaliações.");
        tip.setMaxWidth(640);
        Button b = new Button("Enviar arquivos…");
        b.getStyleClass().addAll("primary", "big");
        b.setOnAction(e -> chooseFiles());
        VBox box = new VBox(16, h, t, b, tip);
        int n = libraryCount();
        if (n > 0) {
            Button open = new Button("Abrir análise da biblioteca");
            open.setOnAction(e -> { if (!loadIndex()) runEngine(List.of(), false); });
            Button clr = new Button("Limpar biblioteca…");
            clr.getStyleClass().add("danger");
            clr.setOnAction(e -> confirmClear());
            HBox libBtns = new HBox(10, open, clr);
            libBtns.setAlignment(Pos.CENTER);
            box.getChildren().addAll(Ui.muted("Biblioteca: " + n + " arquivo(s) já enviado(s). Novos envios são somados a eles, sem sobrescrever."), libBtns);
        }
        box.setAlignment(Pos.CENTER);
        box.getStyleClass().addAll("card", "drop-zone");
        box.setMaxWidth(760);
        box.setPadding(new Insets(40));
        VBox wrap = new VBox(box);
        wrap.setAlignment(Pos.CENTER);
        wrap.setPadding(new Insets(80, 24, 24, 24));
        content.setContent(wrap);
    }

    /** Tela de espera enquanto o motor roda. */
    private final List<Label> stepLabels = new ArrayList<>();

    private TextArea showProgress(List<File> inputs) {
        ProgressIndicator pi = new ProgressIndicator();
        pi.setPrefSize(64, 64);
        Label h = Ui.h1(inputs.isEmpty() ? "Analisando a biblioteca…" : "Recebendo e analisando " + inputs.size() + " arquivo(s)…");
        stepLabels.clear();
        HBox steps = new HBox(8);
        steps.setAlignment(Pos.CENTER);
        for (int i = 0; i < STEPS.length; i++) {
            Label l = new Label((i + 1) + ". " + STEPS[i]);
            l.getStyleClass().add("step");
            stepLabels.add(l);
            steps.getChildren().add(l);
        }
        StringBuilder names = new StringBuilder();
        for (File f : inputs) names.append("• ").append(f.getName()).append('\n');
        Label n = Ui.muted(names.toString().trim());
        TextArea log = new TextArea();
        log.setEditable(false);
        log.setPrefRowCount(8);
        log.setMaxWidth(720);
        log.getStyleClass().add("log");
        VBox box = new VBox(16, pi, h, steps, n, Ui.muted("Isso leva de alguns segundos a 1 minuto por planilha."), log);
        box.setAlignment(Pos.CENTER);
        box.setPadding(new Insets(60, 24, 24, 24));
        shell.setLeft(null);
        content.setContent(box);
        return log;
    }

    private void enableDragAndDrop() {
        shell.setOnDragOver(e -> {
            if (!busy && e.getDragboard().hasFiles()) e.acceptTransferModes(TransferMode.COPY);
            e.consume();
        });
        shell.setOnDragDropped(e -> {
            List<File> files = new ArrayList<>();
            if (e.getDragboard().hasFiles())
                for (File f : e.getDragboard().getFiles())
                    if (f.getName().toLowerCase().endsWith(".xlsx") || f.getName().toLowerCase().endsWith(".docx")) files.add(f);
            e.setDropCompleted(!files.isEmpty());
            e.consume();
            if (files.isEmpty()) status.setText("Arraste os arquivos .xlsx (dados) e .docx (contexto) do MCS Analyzer.");
            else runEngine(files, false);
        });
    }

    // ---------------- dados ----------------
    private boolean loadIndex() {
        clientBox.getItems().clear();
        File idx = new File(root, "output/index.json");
        if (!idx.exists()) return false;
        try {
            Object j = Json.parse(Files.readString(idx.toPath(), StandardCharsets.UTF_8));
            indexJson = j;
            for (Map<String, Object> c : maps(j, "clients")) clientBox.getItems().add(str(c, "client"));
            if (clientBox.getItems().isEmpty()) return false;
            shell.setLeft(sideNav);
            clientBox.setValue(clientBox.getItems().get(0));
            loadClient(clientBox.getValue());
            return true;
        } catch (Exception ex) {
            status.setText("Erro ao ler os resultados: " + ex.getMessage());
            return false;
        }
    }

    private void loadClient(String client) {
        try {
            File f = new File(root, "output/analysis_" + client + ".json");
            analysis = obj(Json.parse(Files.readString(f.toPath(), StandardCharsets.UTF_8)));
            String when = str(analysis, "collected_at");
            collectedLabel.setText("Coleta: " + (when.length() >= 10 ? when.substring(0, 10) : "?")
                    + "  ·  " + str(analysis, "collections_found") + " avaliação(ões)");
            showPage(currentPage);
        } catch (Exception ex) {
            status.setText("Erro ao abrir análise de " + client + ": " + ex.getMessage());
        }
    }

    private void showPage(String key) {
        currentPage = key;
        navButtons.get(key).setSelected(true);
        if (analysis == null) return;
        Consumer<String> go = this::showPage;
        BiFunction<Map<String, Object>, Consumer<String>, Node> b = switch (key) {
            case "saude" -> Pages::health;
            case "riscos" -> Pages::risks;
            case "atualizacoes" -> Pages::updates;
            case "manutencao" -> Pages::maintenance;
            case "roadmap" -> Pages::roadmap;
            case "arquivos" -> (x, y) -> Pages.files(x, indexJson, this::confirmClear);
            default -> Pages::overview;
        };
        content.setContent(b.apply(analysis, go));
        content.setVvalue(0);
    }

    // ---------------- motor ----------------
    private void chooseFiles() {
        if (busy) return;
        FileChooser fc = new FileChooser();
        fc.setTitle("Selecione o Excel (dados) e o Word (contexto) da coleta");
        fc.getExtensionFilters().addAll(
                new FileChooser.ExtensionFilter("Excel e Word do MCS Analyzer (*.xlsx, *.docx)", "*.xlsx", "*.docx"),
                new FileChooser.ExtensionFilter("Excel – dados (*.xlsx)", "*.xlsx"),
                new FileChooser.ExtensionFilter("Word – contexto (*.docx)", "*.docx"));
        if (!lastInputs.isEmpty() && lastInputs.get(0).getParentFile() != null)
            fc.setInitialDirectory(lastInputs.get(0).getParentFile());
        List<File> files = fc.showOpenMultipleDialog(shell.getScene().getWindow());
        if (files != null && !files.isEmpty()) runEngine(files, false);
    }

    private void runEngine(List<File> inputs, boolean retrain) {
        if (busy) return;
        busy = true;
        retrainBtn.setDisable(true);
        TextArea log = showProgress(inputs);
        status.setText("Analisando…");
        Task<Integer> t = new Task<>() {
            @Override protected Integer call() throws Exception {
                return EngineRunner.analyze(root, inputs, retrain, line -> Platform.runLater(() -> {
                    log.appendText(line + "\n");
                    java.util.regex.Matcher m = java.util.regex.Pattern.compile("^\\[etapa (\\d)/5\\]").matcher(line);
                    if (m.find()) markStep(Integer.parseInt(m.group(1)));
                }));
            }
        };
        t.setOnSucceeded(e -> {
            busy = false;
            if (t.getValue() == 0) {
                if (!inputs.isEmpty()) lastInputs = new ArrayList<>(inputs);
                retrainBtn.setDisable(false);
                currentPage = "visao_geral";
                if (loadIndex()) status.setText("Análise concluída.");
                else showError("O motor terminou, mas não gerou resultados.", log.getText());
            } else {
                retrainBtn.setDisable(libraryCount() == 0);
                showError("Não foi possível analisar os arquivos (código " + t.getValue() + ").", log.getText());
            }
        });
        t.setOnFailed(e -> {
            busy = false;
            showError("Não foi possível rodar o Python: " + t.getException().getMessage()
                    + ". Verifique se o Python está instalado (ou defina AGENTE_PYTHON).", log.getText());
        });
        Thread th = new Thread(t, "engine");
        th.setDaemon(true);
        th.start();
    }

    private void showError(String msg, String details) {
        status.setText("Erro na análise.");
        TextArea log = new TextArea(details);
        log.setEditable(false);
        log.setPrefRowCount(12);
        log.getStyleClass().add("log");
        Button again = new Button("Enviar arquivos…");
        again.getStyleClass().add("primary");
        again.setOnAction(e -> chooseFiles());
        VBox box = new VBox(14, Ui.h1("A análise não foi concluída"), Ui.text(msg),
                Ui.muted("Confira se os arquivos são a exportação “todos os KPIs” do MCS Analyzer (.xlsx). Detalhes do motor:"), log, again);
        box.setPadding(new Insets(40, 24, 24, 24));
        box.setMaxWidth(900);
        shell.setLeft(analysis == null ? null : sideNav);
        content.setContent(box);
    }

    private void markStep(int n) {
        for (int i = 0; i < stepLabels.size(); i++) {
            Label l = stepLabels.get(i);
            l.getStyleClass().removeAll("step-done", "step-now");
            if (i < n - 1) l.getStyleClass().add("step-done");
            else if (i == n - 1) l.getStyleClass().add("step-now");
        }
    }

    /** Quantos arquivos já estão na biblioteca (manifest.json). */
    private int libraryCount() {
        File m = new File(EngineRunner.library(root == null ? findRoot() : root), "manifest.json");
        if (!m.exists()) return 0;
        try { return Json.list(Json.parse(Files.readString(m.toPath(), StandardCharsets.UTF_8))).size(); }
        catch (Exception e) { return 0; }
    }

    private void confirmClear() {
        if (busy) return;
        javafx.scene.control.Alert al = new javafx.scene.control.Alert(javafx.scene.control.Alert.AlertType.CONFIRMATION,
                "Apagar todos os arquivos enviados e as análises? Esta ação não pode ser desfeita.",
                javafx.scene.control.ButtonType.CANCEL, javafx.scene.control.ButtonType.OK);
        al.setHeaderText("Limpar biblioteca");
        if (al.showAndWait().orElse(javafx.scene.control.ButtonType.CANCEL) != javafx.scene.control.ButtonType.OK) return;
        busy = true;
        Task<Integer> t = new Task<>() {
            @Override protected Integer call() throws Exception {
                int rc = EngineRunner.clear(root, line -> {});
                File out = new File(root, "output");
                File[] fs = out.listFiles((d, n) -> n.equals("index.json") || (n.startsWith("analysis_") && n.endsWith(".json")));
                if (fs != null) for (File f : fs) f.delete();
                return rc;
            }
        };
        t.setOnSucceeded(e -> { busy = false; indexJson = null; retrainBtn.setDisable(true); status.setText("Biblioteca esvaziada."); showWelcome(); });
        t.setOnFailed(e -> { busy = false; status.setText("Não foi possível limpar a biblioteca."); });
        new Thread(t, "clear").start();
    }

    // ---------------- configuração da IA generativa ----------------
    private File aiConfigFile() { return new File(root, "config/ia.json"); }

    private Map<String, Object> readAiConfig() {
        try {
            File f = aiConfigFile();
            if (f.exists()) return obj(Json.parse(Files.readString(f.toPath(), StandardCharsets.UTF_8)));
        } catch (Exception ignored) { }
        return new LinkedHashMap<>();
    }

    private static String jsonStr(String s) {
        StringBuilder b = new StringBuilder("\"");
        for (char c : s.toCharArray()) {
            if (c == '"' || c == '\\') b.append('\\').append(c);
            else if (c < 0x20) b.append(String.format("\\u%04x", (int) c));
            else b.append(c);
        }
        return b.append('"').toString();
    }

    private void aiSettings() {
        Map<String, Object> cfg = readAiConfig();
        javafx.scene.control.Dialog<javafx.scene.control.ButtonType> d = new javafx.scene.control.Dialog<>();
        d.setTitle("IA generativa");
        d.setHeaderText("Textos individuais por causa e contexto: Claude (nuvem) ou Qwen3 8B (local)");
        javafx.scene.control.CheckBox on = new javafx.scene.control.CheckBox("Usar IA generativa nas análises");
        on.setSelected(!Boolean.FALSE.equals(cfg.get("enabled")));
        final String CLAUDE = "Claude (Anthropic, nuvem)", LOCAL = "Qwen3 8B local (Ollama, sem internet)";
        ComboBox<String> provider = new ComboBox<>();
        provider.getItems().addAll(CLAUDE, LOCAL);
        provider.setValue("local".equals(str(cfg, "provider")) ? LOCAL : CLAUDE);
        javafx.scene.control.TextField localModel = new javafx.scene.control.TextField(
                str(cfg, "local_model").isEmpty() ? "qwen3:8b" : str(cfg, "local_model"));
        javafx.scene.control.TextField localUrl = new javafx.scene.control.TextField(
                str(cfg, "local_url").isEmpty() ? "http://localhost:11434" : str(cfg, "local_url"));
        Label localInfo = Ui.muted("Roda no próprio computador pelo Ollama (ollama.com): nada sai da máquina e não há custo por uso.\n"
                + "Instalação: rode instalar_ia_local.bat (instala o Ollama e baixa o qwen3:8b, ~5 GB). Com GPU de 8 GB+ cada análise leva\n"
                + "poucos minutos; só com CPU, bem mais. Os textos são mais simples que os do Claude.");
        localInfo.setMaxWidth(520);
        VBox localBox = new VBox(8, new Label("Modelo no Ollama:"), localModel, new Label("Endereço do Ollama:"), localUrl, localInfo);
        javafx.scene.control.PasswordField key = new javafx.scene.control.PasswordField();
        key.setPromptText(str(cfg, "api_key").isEmpty() ? "sk-ant-..." : "chave já salva (deixe em branco para manter)");
        ComboBox<String> model = new ComboBox<>();
        model.getItems().addAll("claude-sonnet-5-5", "claude-haiku-5-5", "claude-opus-5-5");
        model.setValue(str(cfg, "model").isEmpty() ? "claude-sonnet-5-5" : str(cfg, "model"));
        Label info = Ui.muted("Sonnet: equilíbrio entre qualidade e custo (recomendado). Haiku: mais rápido e barato. Opus: mais completo.\n"
                + "A chave é salva só neste computador, em config/ia.json. A variável de ambiente ANTHROPIC_API_KEY também funciona.\n"
                + "O que é enviado à API: um resumo da análise (causas, contagens, nomes de ativos e trechos do relatório ABB), não os arquivos.");
        info.setMaxWidth(520);
        VBox claudeBox = new VBox(8, new Label("Chave da API (console.anthropic.com):"), key, new Label("Modelo:"), model, info);
        Runnable sync = () -> {
            boolean loc = LOCAL.equals(provider.getValue());
            localBox.setVisible(loc); localBox.setManaged(loc);
            claudeBox.setVisible(!loc); claudeBox.setManaged(!loc);
            if (d.getDialogPane().getScene() != null) d.getDialogPane().getScene().getWindow().sizeToScene();
        };
        provider.setOnAction(e -> sync.run());
        sync.run();
        VBox box = new VBox(10, on, new Label("Provedor:"), provider, claudeBox, localBox);
        box.setPadding(new Insets(10));
        d.getDialogPane().setContent(box);
        d.getDialogPane().getButtonTypes().addAll(javafx.scene.control.ButtonType.CANCEL, javafx.scene.control.ButtonType.OK);
        d.getDialogPane().getStylesheets().addAll(shell.getScene().getStylesheets());
        if (d.showAndWait().orElse(javafx.scene.control.ButtonType.CANCEL) != javafx.scene.control.ButtonType.OK) return;
        String k = key.getText().isBlank() ? str(cfg, "api_key") : key.getText().trim();
        boolean loc = LOCAL.equals(provider.getValue());
        String lm = localModel.getText().isBlank() ? "qwen3:8b" : localModel.getText().trim();
        String lu = localUrl.getText().isBlank() ? "http://localhost:11434" : localUrl.getText().trim();
        String json = "{\n \"enabled\": " + on.isSelected() + ",\n \"provider\": " + jsonStr(loc ? "local" : "claude")
                + ",\n \"api_key\": " + jsonStr(k) + ",\n \"model\": " + jsonStr(model.getValue())
                + ",\n \"local_model\": " + jsonStr(lm) + ",\n \"local_url\": " + jsonStr(lu) + "\n}\n";
        try {
            aiConfigFile().getParentFile().mkdirs();
            Files.writeString(aiConfigFile().toPath(), json, StandardCharsets.UTF_8);
            status.setText(!on.isSelected() ? "IA generativa desligada."
                    : loc ? "IA local (" + lm + ") configurada. Deixe o Ollama aberto e use “Reanalisar” para gerar os textos."
                    : k.isEmpty() ? "IA ligada, mas sem chave." : "IA generativa configurada. Use “Reanalisar” para gerar os textos.");
        } catch (Exception ex) {
            status.setText("Não foi possível salvar a configuração: " + ex.getMessage());
        }
    }

    // ---------------- capturas de tela (documentação / testes) ----------------
    private void snapshotAll(Stage stage, Scene scene, File dir) throws Exception {
        dir.mkdirs();
        stage.show();
        for (String client : List.copyOf(clientBox.getItems())) {
            clientBox.setValue(client);
            loadClient(client);
            for (String page : PAGES.keySet()) {
                showPage(page);
                Node n = content.getContent();
                ((Region) n).setPrefWidth(1360 - 230);
                n.applyCss();
                ((Region) n).layout();
                scene.getRoot().applyCss();
                scene.getRoot().layout();
                WritableImage img = n.snapshot(new SnapshotParameters(), null);
                write(img, new File(dir, client + "_" + page + ".png"));
            }
        }
        write(scene.snapshot(null), new File(dir, "janela.png"));
        showWelcome();
        scene.getRoot().applyCss();
        scene.getRoot().layout();
        write(scene.snapshot(null), new File(dir, "inicio.png"));
        showProgress(List.of(new File("Cliente Halliday - todos os KPIs.xlsx"), new File("Cliente Halliday_Performance_Detailed_AllResults_English.docx")));
        markStep(3);
        scene.getRoot().applyCss();
        scene.getRoot().layout();
        write(scene.snapshot(null), new File(dir, "analisando.png"));
        Platform.exit();
    }

    private static void write(WritableImage img, File f) throws Exception {
        int w = (int) img.getWidth(), h = (int) img.getHeight();
        BufferedImage bi = new BufferedImage(w, h, BufferedImage.TYPE_INT_ARGB);
        PixelReader pr = img.getPixelReader();
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) bi.setRGB(x, y, pr.getArgb(x, y));
        javax.imageio.ImageIO.write(bi, "png", f);
    }
}
