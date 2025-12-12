import React, { useState, useEffect } from "react";
import { X } from "lucide-react";
import { QnAPair } from "../../../services/adminDashboardService";
import { decodeHtml64 } from "@/utils/html64Decoder";
import { useTranslation } from "@/utils/translations";

type Props = {
  qna: QnAPair | null; // null for add mode
  onSave: (questions: string[], answer: string) => Promise<void>;
  onClose: () => void;
  selectedLanguage?: string;
};

export default function QnAEditModal({ qna, onSave, onClose, selectedLanguage = "English" }: Props) {
  const { t } = useTranslation(selectedLanguage);
  const isEditMode = qna !== null;
  const [questions, setQuestions] = useState<string[]>(qna?.questions || []);
  const [answer, setAnswer] = useState(qna?.answer || "");
  const [saving, setSaving] = useState(false);
  const [questionInput, setQuestionInput] = useState("");

  useEffect(() => {
    if (qna) {
      setQuestions(qna.questions || []);
      // Decode HTML64 format if present
      const decodedAnswer = decodeHtml64(qna.answer || "");
      setAnswer(decodedAnswer);
    } else {
      // Add mode - reset to empty
      setQuestions([]);
      setAnswer("");
    }
  }, [qna]);

  const handleAddQuestion = () => {
    if (questionInput.trim() && !questions.includes(questionInput.trim())) {
      setQuestions([...questions, questionInput.trim()]);
      setQuestionInput("");
    }
  };

  const handleRemoveQuestion = (index: number) => {
    setQuestions(questions.filter((_, i) => i !== index));
  };

  const handleSave = async () => {
    // Filter out empty or whitespace-only questions
    const validQuestions = questions.filter(q => q.trim().length > 0);
    
    if (validQuestions.length === 0) {
      alert(t("pleaseAddAtLeastOneQuestion"));
      return;
    }
    if (!answer.trim()) {
      alert(t("pleaseProvideAnAnswer"));
      return;
    }
    setSaving(true);
    try {
      // Pass only valid (non-empty) questions to the save handler
      await onSave(validQuestions, answer.trim());
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-lg max-w-4xl w-full max-h-[90vh] overflow-y-auto">
        <div className="flex items-start justify-between p-6 border-b border-gray-200">
          <h2 className="text-xl font-semibold">{isEditMode ? t("editQnaPair") : t("addQnaPair")}</h2>
          <button
            onClick={onClose}
            className="rounded-full p-2 hover:bg-gray-100 text-muted-foreground"
            aria-label="Close"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="p-6 space-y-6">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              {t("questions")} <span className="text-red-500">*</span>
            </label>
            <div className="space-y-2">
              {questions.map((q, index) => (
                <div key={index} className="flex items-center gap-2">
                  <input
                    type="text"
                    value={q}
                    onChange={(e) => {
                      const updated = [...questions];
                      updated[index] = e.target.value;
                      setQuestions(updated);
                    }}
                    className="flex-1 rounded-md border border-gray-200 px-3 py-2 shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                  <button
                    onClick={() => handleRemoveQuestion(index)}
                    className="p-2 text-red-600 hover:bg-red-50 rounded-full"
                    type="button"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              ))}
              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={questionInput}
                  onChange={(e) => setQuestionInput(e.target.value)}
                  onKeyPress={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      handleAddQuestion();
                    }
                  }}
                  placeholder={t("addQuestionVariation")}
                  className="flex-1 rounded-md border border-gray-200 px-3 py-2 shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
                <button
                  onClick={handleAddQuestion}
                  className="px-4 py-2 bg-[#083F4B] text-white rounded-md hover:opacity-95"
                  type="button"
                >
                  {t("add")}
                </button>
              </div>
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              {t("answer")} <span className="text-red-500">*</span>
            </label>
            <textarea
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              rows={10}
              className="w-full h-[250px] resize-none rounded-md border border-gray-200 px-3 py-2 shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500 font-mono text-sm"
              placeholder={t("enterAnswerHtmlSupported")}
            />
            {/* <p className="mt-1 text-xs text-gray-500">
              {t("htmlFormattingSupported")}
            </p> */}
          </div>
        </div>

        <div className="flex justify-end gap-3 p-6 border-t border-gray-200">
          <button
            onClick={onClose}
            className="px-4 py-2 border border-gray-300 rounded-md text-gray-700 hover:bg-gray-50"
            disabled={saving}
          >
            {t("cancel")}
          </button>
          <button
            onClick={handleSave}
            disabled={saving || questions.filter(q => q.trim().length > 0).length === 0 || !answer.trim()}
            className="px-4 py-2 bg-[#083F4B] text-white rounded-md hover:opacity-95 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {saving ? t("saving") : t("saveChanges")}
          </button>
        </div>
      </div>
    </div>
  );
}

