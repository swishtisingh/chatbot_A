import React, { useState, useEffect, useRef } from "react";
import { X } from "lucide-react";
import { Editor } from "@tinymce/tinymce-react";
import { QnAPair } from "../../../services/adminDashboardService";
import { decodeHtml64 } from "@/utils/html64Decoder";
import { useTranslation } from "@/utils/translations";

// Import TinyMCE core and required modules for self-hosted setup
// This ensures TinyMCE is loaded locally without requiring an API key
import 'tinymce/tinymce';
import 'tinymce/themes/silver';
import 'tinymce/models/dom';
import 'tinymce/icons/default';
import 'tinymce/skins/ui/oxide/skin.min.css';
import 'tinymce/skins/content/default/content.min.css';
// Import plugins
import 'tinymce/plugins/advlist';
import 'tinymce/plugins/autolink';
import 'tinymce/plugins/lists';
import 'tinymce/plugins/link';
import 'tinymce/plugins/charmap';
import 'tinymce/plugins/anchor';
import 'tinymce/plugins/searchreplace';
import 'tinymce/plugins/visualblocks';
import 'tinymce/plugins/code';
import 'tinymce/plugins/insertdatetime';
import 'tinymce/plugins/media';
import 'tinymce/plugins/table';
import 'tinymce/plugins/help';
import 'tinymce/plugins/wordcount';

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
  const editorRef = useRef<any>(null);

  // Ensure TinyMCE is available (imports should make it available globally)
  useEffect(() => {
    // This effect ensures TinyMCE is loaded before the Editor component tries to use it
    // The imports at the top of the file should handle this, but this is a safeguard
    if (typeof window !== 'undefined' && !(window as any).tinymce) {
      console.warn('TinyMCE not found - make sure all imports are correct');
    }
  }, []);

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
      // Get HTML content from TinyMCE editor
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

  // TinyMCE configuration - using self-hosted TinyMCE (no API key required)
  // Note: For production, you can get a free development license key from https://www.tiny.cloud/
  // For now, using 'gpl' license type which allows free use under GPL license
  // Set language based on selectedLanguage prop - use useMemo to recreate config when language changes
  const tinyMCELanguage = selectedLanguage === "Japanese" ? "ja" : "en";
  
  // Use useMemo to recreate editor config when language changes
  const editorConfig = React.useMemo(() => ({
    height: 300,
    menubar: false,
    language: tinyMCELanguage, // Set TinyMCE language to match app language
    // Load language file from local public folder (no tracking prevention, no CORS issues)
    language_url: `/langs/${tinyMCELanguage}.js`,
    plugins: [
      'advlist', 'autolink', 'lists', 'link', 'charmap',
      'anchor', 'searchreplace', 'visualblocks', 'code',
      'insertdatetime', 'media', 'table', 'wordcount'
      // Removed 'help' plugin to avoid language file loading errors
    ],
    toolbar: 'undo redo | formatselect | ' +
      'bold italic underline strikethrough | ' +
      'forecolor backcolor | ' +
      'alignleft aligncenter alignright alignjustify | ' +
      'bullist numlist | ' +
      'link table | ' +
      'removeformat',
    // Color options (built into TinyMCE core, no plugin needed)
    color_map: [
      '000000', 'Black',
      '993300', 'Dark Red',
      '333300', 'Dark Yellow',
      '003300', 'Dark Green',
      '003366', 'Dark Aqua',
      '000080', 'Dark Blue',
      '333399', 'Dark Purple',
      '333333', 'Dark Gray',
      '800000', 'Maroon',
      'FF6600', 'Orange',
      '808000', 'Olive',
      '008000', 'Green',
      '008080', 'Teal',
      '0000FF', 'Blue',
      '666699', 'Gray Blue',
      '808080', 'Gray',
      'FF0000', 'Red',
      'FF9900', 'Amber',
      '99CC00', 'Yellow Green',
      '339966', 'Sea Green',
      '33CCCC', 'Turquoise',
      '3366FF', 'Light Blue',
      '800080', 'Purple',
      '999999', 'Light Gray',
      'FF00FF', 'Magenta',
      'FFCC00', 'Gold',
      'FFFF00', 'Yellow',
      '00FF00', 'Lime',
      '00FFFF', 'Aqua',
      '00CCFF', 'Sky Blue',
      '9933FF', 'Light Purple',
      'FFFFFF', 'White',
      'FF99CC', 'Pink',
      'FFCC99', 'Peach',
      'FFFF99', 'Light Yellow',
      'CCFFCC', 'Light Green',
      'CCFFFF', 'Light Aqua',
      '99CCFF', 'Light Sky Blue',
      'CC99FF', 'Light Purple'
    ],
    content_style: 'body { font-family: Lato, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; font-size: 14px; }',
    branding: false,
    promotion: false,
    resize: false,
    // Table plugin configuration
    table_toolbar: 'tableprops tabledelete | tableinsertrowbefore tableinsertrowafter tabledeleterow | tableinsertcolbefore tableinsertcolafter tabledeletecol',
    table_default_attributes: {
      border: '1',
      cellpadding: '5',
      cellspacing: '0'
    },
    table_default_styles: {
      'border-collapse': 'collapse',
      'width': '100%',
      'margin': '10px 0'
    },
    // Preserve all HTML content including tables
    valid_elements: '*[*]',
    extended_valid_elements: 'table[*],tr[*],td[*],th[*],tbody[*],thead[*],tfoot[*]',
    // Link configuration - always open in new window (no option to choose)
    default_link_target: '_blank',
    link_default_protocol: 'https',
    // Completely remove target selection from link dialog
    link_target_list: false,
    // Customize link dialog to hide target field completely
    setup: (editor: any) => {
      // Use multiple approaches to ensure target field is hidden
      const hideTargetField = () => {
        try {
          const windows = editor.windowManager.getWindows();
          if (windows && windows.length > 0) {
            const dialog = windows[0];
            const rootEl = dialog.getRootEl();
            
            // Method 1: Hide by label text (most reliable)
            const formGroups = rootEl.querySelectorAll('.tox-form__group');
            formGroups.forEach((group: Element) => {
              const label = group.querySelector('label, .tox-label');
              if (label) {
                const labelText = label.textContent?.toLowerCase() || '';
                if (labelText.includes('open link in') || 
                    labelText.includes('target') ||
                    labelText.includes('link target')) {
                  (group as HTMLElement).style.display = 'none';
                  (group as HTMLElement).setAttribute('hidden', 'true');
                }
              }
            });
            
            // Method 2: Hide by field name/ID
            const targetFields = rootEl.querySelectorAll(
              'select[name="target"], #target, [name="target"], [data-name="target"], [data-alloy-name="target"]'
            );
            targetFields.forEach((field: Element) => {
              const formGroup = (field as HTMLElement).closest('.tox-form__group');
              if (formGroup) {
                (formGroup as HTMLElement).style.display = 'none';
                (formGroup as HTMLElement).setAttribute('hidden', 'true');
              } else {
                (field as HTMLElement).style.display = 'none';
                (field as HTMLElement).setAttribute('hidden', 'true');
              }
            });
          }
        } catch (err) {
          // Silently fail
        }
      };
      
      // Hide when link dialog opens
      editor.on('ExecCommand', (e: any) => {
        if (e.command === 'mceLink') {
          setTimeout(hideTargetField, 50);
          setTimeout(hideTargetField, 150);
          setTimeout(hideTargetField, 300);
        }
      });
      
      // Also hide when dialog is shown
      editor.on('OpenWindow', (e: any) => {
        if (e.window && e.window.settings && e.window.settings.title && 
            e.window.settings.title.toLowerCase().includes('link')) {
          setTimeout(hideTargetField, 50);
          setTimeout(hideTargetField, 150);
        }
      });
    },
  }), [tinyMCELanguage]); // Recreate config when language changes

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
            <div className="border border-gray-200 rounded-md bg-white" style={{ minHeight: '300px' }}>
              <Editor
                key={tinyMCELanguage} // Force re-render when language changes
                ref={editorRef}
                onInit={(evt, editor) => {
                  editorRef.current = editor;
                }}
                  value={answer}
                onEditorChange={(content) => {
                  setAnswer(content);
                }}
                init={editorConfig}
                tinymceScriptSrc={undefined} // Use imported TinyMCE, don't load from CDN
                licenseKey={"gpl"} // Use GPL for open source, or set VITE_TINYMCE_LICENSE_KEY for commercial license
              />
            </div>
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
