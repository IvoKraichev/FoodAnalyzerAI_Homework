/**
 * Клиентска логика на FoodAnalyzerAI с jQuery и Bootstrap 5.
 * Изпраща изображение към синхронния или асинхронния Python ендпойнт,
 * визуализира върнатия JSON обект и генерира таблица с макронутриентите.
 */

$(function () {
    let latestJsonData = null;
    let selectedSampleBlob = null;

    const allergenBadgeClasses = {
        "глутен": "bg-warning-subtle text-warning-emphasis border-warning-subtle",
        "яйца": "bg-info-subtle text-info-emphasis border-info-subtle",
        "млечни продукти": "bg-primary-subtle text-primary-emphasis border-primary-subtle",
        "фъстъци": "bg-danger-subtle text-danger-emphasis border-danger-subtle",
        "ядки": "bg-danger-subtle text-danger-emphasis border-danger-subtle",
        "соя": "bg-success-subtle text-success-emphasis border-success-subtle",
        "риба": "bg-info-subtle text-info-emphasis border-info-subtle",
        "сусам": "bg-warning-subtle text-warning-emphasis border-warning-subtle"
    };

    function showError(message) {
        $("#alertMessage").text(message);
        $("#alertContainer").removeClass("d-none");
    }

    function hideError() {
        $("#alertContainer").addClass("d-none");
    }

    $("#closeAlertBtn").on("click", function () {
        hideError();
    });

    function syntaxHighlightJson(jsonObj) {
        const pretty = JSON.stringify(jsonObj, null, 2)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;");

        return pretty.replace(
            /("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+\-]?\d+)?)/g,
            function (match) {
                let cls = "json-number";
                if (/^"/.test(match)) {
                    cls = /:$/.test(match) ? "json-key" : "json-string";
                } else if (/true|false|null/.test(match)) {
                    cls = "json-boolean";
                }
                return '<span class="' + cls + '">' + match + "</span>";
            }
        );
    }

    function showImagePreview(fileOrBlob, fileName) {
        const reader = new FileReader();
        reader.onload = function (e) {
            $("#imagePreview").attr("src", e.target.result);
            $("#previewWrapper").removeClass("d-none");
            const sizeKb = (fileOrBlob.size / 1024).toFixed(1);
            $("#fileInfoBadge")
                .text(fileName + " (" + sizeKb + " KB)")
                .removeClass("d-none");
        };
        reader.readAsDataURL(fileOrBlob);
    }

    // Обработка на избор на файл
    $("#imageInput").on("change", function () {
        hideError();
        selectedSampleBlob = null;
        const files = this.files;
        if (files && files.length > 0) {
            showImagePreview(files[0], files[0].name);
        }
    });

    // Drag & Drop поддръжка с jQuery
    const $dropZone = $("#dropZone");
    $dropZone.on("dragover dragenter", function (e) {
        e.preventDefault();
        e.stopPropagation();
        $dropZone.addClass("dragover");
    });

    $dropZone.on("dragleave drop", function (e) {
        e.preventDefault();
        e.stopPropagation();
        $dropZone.removeClass("dragover");
    });

    $dropZone.on("drop", function (e) {
        const dt = e.originalEvent.dataTransfer;
        if (dt && dt.files && dt.files.length > 0) {
            $("#imageInput")[0].files = dt.files;
            $("#imageInput").trigger("change");
        }
    });

    // Зареждане на вградената примерна снимка за бърз тест
    $("#loadSampleBtn").on("click", function () {
        hideError();
        fetch("/static/img/sample_meal.png")
            .then(function (res) {
                if (!res.ok) {
                    throw new Error("Неуспешно зареждане на примерната снимка.");
                }
                return res.blob();
            })
            .then(function (blob) {
                selectedSampleBlob = blob;
                $("#imageInput").val("");
                showImagePreview(blob, "sample_meal.png");
            })
            .catch(function (err) {
                showError(err.message);
            });
    });

    function updateMacroCaloriesProgress(totals) {
        const proteins = Number(totals.proteins_g) || 0;
        const fats = Number(totals.fats_g) || 0;
        const carbs = Number(totals.carbs_g) || 0;

        const proteinKcal = proteins * 4;
        const fatKcal = fats * 9;
        const carbKcal = carbs * 4;
        const totalMacroKcal = proteinKcal + fatKcal + carbKcal;

        const parts = [
            {
                progressId: "#proteinCaloriesProgress",
                labelId: "#proteinCaloriesLabel",
                kcal: proteinKcal,
            },
            {
                progressId: "#fatCaloriesProgress",
                labelId: "#fatCaloriesLabel",
                kcal: fatKcal,
            },
            {
                progressId: "#carbCaloriesProgress",
                labelId: "#carbCaloriesLabel",
                kcal: carbKcal,
            },
        ];

        parts.forEach(function (part) {
            const percent = totalMacroKcal > 0
                ? (part.kcal / totalMacroKcal) * 100
                : 0;

            $(part.progressId)
                .css("width", percent + "%")
                .attr("aria-valuenow", percent.toFixed(1));

            $(part.labelId).text(
                part.kcal.toFixed(1) + " kcal (" + percent.toFixed(1) + "%)"
            );
        });

        const displayedTotal = Number(totals.estimated_kcal);
        $("#macroCaloriesTotal").text(
            (Number.isFinite(displayedTotal) ? displayedTotal : totalMacroKcal).toFixed(1)
            + " kcal"
        );
    }

    // Рендериране на резултата в JSON панела и Bootstrap таблицата
    function renderAnalysisResult(data) {
        latestJsonData = data;

        // 1. Показване на форматирания JSON обект на подходящо място в интерфейса
        $("#jsonOutput").html(syntaxHighlightJson(data));
        $("#copyJsonBtn, #downloadJsonBtn").prop("disabled", false);

        // 2. Попълване на обобщените карти и таблицата
        $("#dishTitle").text(data.dish_name || "Анализирани хранителни продукти");
        $("#metaModeBadge")
            .text((data.model_used || "gemini") + " · " + (data.execution_mode || "sync"))
            .removeClass("d-none");

        const totals = data.totals || {};
        updateMacroCaloriesProgress(totals);
        $("#totalGrams, #footGrams").text(Number(totals.estimated_grams || 0).toFixed(1));
        $("#totalProteins, #footProteins").text(Number(totals.proteins_g || 0).toFixed(1));
        $("#totalFats, #footFats").text(Number(totals.fats_g || 0).toFixed(1));
        $("#totalCarbs, #footCarbs").text(Number(totals.carbs_g || 0).toFixed(1));
        $("#totalKcal").text(Number(totals.estimated_kcal || 0).toFixed(0));

        const $tbody = $("#ingredientsTableBody").empty();
        const ingredients = Array.isArray(data.ingredients) ? data.ingredients : [];

        if (ingredients.length === 0) {
            $tbody.append(
                '<tr><td colspan="5" class="text-center text-muted py-3">Не са открити хранителни съставки на изображението.</td></tr>'
            );
        } else {
            $.each(ingredients, function (_idx, item) {
                const $row = $("<tr>");
                const $ingredientCell = $("<td>").addClass("fw-semibold");
                $ingredientCell.append($("<div>").text(item.name));

                const allergens = Array.isArray(item.allergens)
                    ? item.allergens
                        .filter(function (allergen) {
                            return typeof allergen === "string";
                        })
                        .map(function (allergen) {
                            return allergen.trim();
                        })
                        .filter(Boolean)
                    : [];

                if (allergens.length > 0) {
                    const $badges = $("<div>").addClass("d-flex flex-wrap gap-1 mt-1");

                    allergens.forEach(function (allergen) {
                        const colorClasses =
                            allergenBadgeClasses[allergen.toLocaleLowerCase("bg-BG")] ||
                            "bg-secondary-subtle text-secondary-emphasis border-secondary-subtitle";

                        const $badge = $("<span>")
                            .addClass("badge rounded-pill border " + colorClasses)
                            .text(allergen);

                        $badges.append($badge);
                    });

                    $ingredientCell.append($badges);
                }

                $row.append($ingredientCell);

                $row.append($("<td>").addClass("text-end").text(Number(item.estimated_grams).toFixed(1)));
                $row.append($("<td>").addClass("text-end text-primary").text(Number(item.proteins_g).toFixed(1)));
                $row.append($("<td>").addClass("text-end text-warning-emphasis").text(Number(item.fats_g).toFixed(1)));
                $row.append($("<td>").addClass("text-end text-success").text(Number(item.carbs_g).toFixed(1)));
                $tbody.append($row);
            });
        }

        $("#analysisNotes").text(data.notes || "");
        $("#emptySummaryState").addClass("d-none");
        $("#nutritionSummaryContent").removeClass("d-none");
    }

    // Изпращане на AJAX заявка чрез jQuery
    $("#analyzeForm").on("submit", function (e) {
        e.preventDefault();
        hideError();

        const fileInput = $("#imageInput")[0];
        const hasUploadedFile = fileInput.files && fileInput.files.length > 0;

        if (!hasUploadedFile && !selectedSampleBlob) {
            showError("Моля, изберете снимка с хранителни продукти или натиснете „Зареди примерна снимка“.");
            return;
        }

        const formData = new FormData();
        if (hasUploadedFile) {
            formData.append("image", fileInput.files[0]);
        } else {
            formData.append("image", selectedSampleBlob, "sample_meal.png");
        }
        formData.append("model", $("#modelSelect").val());

        const mode = $("input[name='executionMode']:checked").val();
        const endpoint = mode === "async" ? "/api/analyze-async" : "/api/analyze";

        $("#submitBtn").prop("disabled", true);
        $("#submitBtnText").addClass("d-none");
        $("#submitSpinner").removeClass("d-none");

        $.ajax({
            url: endpoint,
            type: "POST",
            data: formData,
            processData: false,
            contentType: false,
            dataType: "json",
            success: function (responseJson) {
                renderAnalysisResult(responseJson);
            },
            error: function (jqXHR) {
                let errMsg = "Възникна грешка при анализа на изображението.";
                if (jqXHR.responseJSON && jqXHR.responseJSON.error) {
                    errMsg = jqXHR.responseJSON.error;
                }
                showError(errMsg);
            },
            complete: function () {
                $("#submitBtn").prop("disabled", false);
                $("#submitSpinner").addClass("d-none");
                $("#submitBtnText").removeClass("d-none");
            }
        });
    });

    // Копиране на JSON в клипборда
    $("#copyJsonBtn").on("click", function () {
        if (!latestJsonData) return;
        const raw = JSON.stringify(latestJsonData, null, 2);
        navigator.clipboard.writeText(raw).then(function () {
            const $btn = $("#copyJsonBtn");
            const originalHtml = $btn.html();
            $btn.html('<i class="bi bi-check2 me-1"></i>Копирано!');
            setTimeout(function () {
                $btn.html(originalHtml);
            }, 1800);
        });
    });

    // Изтегляне на JSON файл
    $("#downloadJsonBtn").on("click", function () {
        if (!latestJsonData) return;
        const blob = new Blob([JSON.stringify(latestJsonData, null, 2)], {
            type: "application/json;charset=utf-8"
        });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = "nutrition_analysis.json";
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
    });
});
