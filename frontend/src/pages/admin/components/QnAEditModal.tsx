import React, { useState, useEffect, useMemo } from "react";
import { X } from "lucide-react";
import ReactQuill from "react-quill";
import "react-quill/dist/quill.snow.css";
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

  // Helper function to check if HTML content is empty
  const isHtmlEmpty = (html: string): boolean => {
    if (!html) return true;
    // Remove HTML tags and check if there's any text content
    const textContent = html.replace(/<[^>]*>/g, "").trim();
    return textContent.length === 0;
  };

  const handleSave = async () => {
    // Include questionInput as part of valid questions if it has content
    const allQuestions = [...questions];
    if (questionInput.trim() && !questions.includes(questionInput.trim())) {
      allQuestions.push(questionInput.trim());
    }
    
    // Filter out empty or whitespace-only questions
    const validQuestions = allQuestions.filter(q => q.trim().length > 0);
    
    if (validQuestions.length === 0) {
      alert(t("pleaseAddAtLeastOneQuestion"));
      return;
    }
    if (isHtmlEmpty(answer)) {
      alert(t("pleaseProvideAnAnswer"));
      return;
    }
    setSaving(true);
    try {
      // ReactQuill outputs HTML, which is what Azure QnA expects
      // Prepend <b>Q) {{input.text}}</b> to every answer before saving
      let finalAnswer = answer.trim();
      
      // Remove the prefix if it already exists (to avoid duplicates)
      finalAnswer = finalAnswer.replace(/<b>\s*Q\)\s*\{\{input\.text\}\}\s*<\/b>\s*/gi, '');
      finalAnswer = finalAnswer.replace(/Q\)\s*\{\{input\.text\}\}\s*/gi, '');
      
      // Prepend the required prefix
      const prefix = '<b>Q) {{input.text}}</b>';
      finalAnswer = prefix + finalAnswer;
      
      await onSave(validQuestions, finalAnswer);
    } finally {
      setSaving(false);
    }
  };

  // Configure ReactQuill toolbar
  const quillModules = useMemo(() => ({
    toolbar: {
      container: [
        [{ 'header': [1, 2, 3, false] }],
        ['bold', 'italic', 'underline', 'strike'],
        ['blockquote', 'code-block'],
        [{ 'list': 'ordered'}, { 'list': 'bullet' }],
        [{ 'script': 'sub'}, { 'script': 'super' }],
        [{ 'indent': '-1'}, { 'indent': '+1' }],
        ['link'],
        [{ 'color': [] }, { 'background': [] }],
        [{ 'align': [] }],
        ['clean']
      ],
    },
  }), []);

  const quillFormats = [
    'header',
    'bold', 'italic', 'underline', 'strike',
    'blockquote', 'code-block',
    'list', 'bullet',
    'script',
    'indent',
    'link',
    'color', 'background',
    'align'
  ];

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50 p-3 sm:p-4" style={{ overflow: 'visible' }}>
      <div className="bg-white rounded-lg max-w-4xl w-full max-h-[95vh] sm:max-h-[90vh] overflow-y-auto" style={{ position: 'relative' }}>
        <div className="flex items-start justify-between p-4 sm:p-6 border-b border-gray-200">
          <h2 className="text-lg sm:text-xl font-semibold pr-2">{isEditMode ? t("editQnaPair") : t("addQnaPair")}</h2>
          <button
            onClick={onClose}
            className="rounded-full p-1.5 sm:p-2 hover:bg-gray-100 text-muted-foreground flex-shrink-0"
            aria-label="Close"
          >
            <X className="h-4 w-4 sm:h-5 sm:w-5" />
          </button>
        </div>

        <div className="p-4 sm:p-6 space-y-4 sm:space-y-6">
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
                    className="flex-1 rounded-md border border-gray-200 px-2 sm:px-3 py-1.5 sm:py-2 text-sm shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                  <button
                    onClick={() => handleRemoveQuestion(index)}
                    className="p-1.5 sm:p-2 text-red-600 hover:bg-red-50 rounded-full flex-shrink-0"
                    type="button"
                  >
                    <X className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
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
                  className="flex-1 rounded-md border border-gray-200 px-2 sm:px-3 py-1.5 sm:py-2 text-sm shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
                />
                <button
                  onClick={handleAddQuestion}
                  className="px-3 sm:px-4 py-1.5 sm:py-2 bg-[#083F4B] text-white rounded-md hover:opacity-95 text-sm whitespace-nowrap flex-shrink-0"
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
            <div className="border border-gray-200 rounded-md bg-white" style={{ position: 'relative', overflow: 'visible' }}>
              <div className="[&_.ql-container]:h-[250px] sm:[&_.ql-container]:h-[300px]">
                <ReactQuill
                  theme="snow"
                  value={answer}
                  onChange={setAnswer}
                  modules={quillModules}
                  formats={quillFormats}
                  placeholder={t("enterAnswerHtmlSupported")}
                  style={{ 
                    display: 'flex',
                    flexDirection: 'column'
                  }}
                  className="bg-white"
                />
              </div>
            </div>
            {/* <p className="mt-2 text-xs text-gray-500">
              {t("htmlFormattingSupported") || "You can format text, add links, and use rich text formatting. The content will be saved as HTML."}
            </p> */}
          </div>
        </div>

        <div className="flex flex-col sm:flex-row justify-end gap-2 sm:gap-3 p-4 sm:p-6 border-t border-gray-200">
          <button
            onClick={onClose}
            className="px-4 py-2 border border-gray-300 rounded-md text-gray-700 hover:bg-gray-50 text-sm sm:text-base order-2 sm:order-1"
            disabled={saving}
          >
            {t("cancel")}
          </button>
          <button
            onClick={handleSave}
            disabled={saving || (questions.filter(q => q.trim().length > 0).length === 0 && !questionInput.trim()) || isHtmlEmpty(answer)}
            className="px-4 py-2 bg-[#083F4B] text-white rounded-md hover:opacity-95 disabled:opacity-50 disabled:cursor-not-allowed text-sm sm:text-base order-1 sm:order-2"
          >
            {saving ? t("saving") : t("saveChanges")}
          </button>
        </div>
      </div>
    </div>
  );
}

