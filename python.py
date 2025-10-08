import streamlit as st
import pandas as pd
from google import genai
from google.genai.errors import APIError
import time # Dùng cho hiệu ứng đánh máy (typing effect)

# --- Cấu hình Trang Streamlit ---
st.set_page_config(
    page_title="App Phân Tích & Hỏi Đáp Tài Chính Gemini",
    layout="wide"
)

st.title("Ứng dụng Phân Tích Báo Cáo Tài Chính & Trợ lý AI 📊")

# =======================================================================
# I. KHỞI TẠO VÀ CẤU HÌNH GEMINI (Chạy một lần)
# =======================================================================

# --- Khởi tạo và Cấu hình Gemini Client ---
try:
    # Lấy Khóa API từ secrets.toml hoặc biến môi trường
    api_key = st.secrets["GEMINI_API_KEY"]
    client = genai.Client(api_key=api_key)
except KeyError:
    st.error("Lỗi: Không tìm thấy 'GEMINI_API_KEY' trong file .streamlit/secrets.toml. Vui lòng kiểm tra cấu hình.")
    st.stop()
except Exception as e:
    st.error(f"Lỗi khi khởi tạo Gemini Client: {e}")
    st.stop()

# --- Khởi tạo Lịch sử Chat và Chat Session ---
if "messages" not in st.session_state:
    st.session_state.messages = []

# Kiểm tra và khởi tạo một chat session mới nếu chưa có
if "chat_session" not in st.session_state:
    st.session_state.chat_session = client.chats.create(
        model="gemini-2.5-flash",
        # Hướng dẫn hệ thống cụ thể cho bối cảnh tài chính
        system_instruction="Bạn là một chuyên gia tư vấn tài chính và đầu tư giàu kinh nghiệm. Hãy trả lời các câu hỏi của người dùng một cách chính xác, trung lập và hữu ích. Giữ giọng điệu chuyên nghiệp và thân thiện.",
    )

# =======================================================================
# II. CÁC HÀM XỬ LÝ DỮ LIỆU
# =======================================================================

@st.cache_data
def process_financial_data(df):
    """Thực hiện các phép tính Tăng trưởng và Tỷ trọng."""
    
    # Đảm bảo các giá trị là số để tính toán
    numeric_cols = ['Năm trước', 'Năm sau']
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
    
    # 1. Tính Tốc độ Tăng trưởng
    df['Tốc độ tăng trưởng (%)'] = (
        (df['Năm sau'] - df['Năm trước']) / df['Năm trước'].replace(0, 1e-9)
    ) * 100

    # 2. Tính Tỷ trọng theo Tổng Tài sản
    tong_tai_san_row = df[df['Chỉ tiêu'].str.contains('TỔNG CỘNG TÀI SẢN', case=False, na=False)]
    
    if tong_tai_san_row.empty:
        raise ValueError("Không tìm thấy chỉ tiêu 'TỔNG CỘNG TÀI SẢN'.")

    tong_tai_san_N_1 = tong_tai_san_row['Năm trước'].iloc[0]
    tong_tai_san_N = tong_tai_san_row['Năm sau'].iloc[0]
    
    # Xử lý mẫu số bằng 1e-9 để tránh chia cho 0
    divisor_N_1 = tong_tai_san_N_1 if tong_tai_san_N_1 != 0 else 1e-9
    divisor_N = tong_tai_san_N if tong_tai_san_N != 0 else 1e-9

    # Tính tỷ trọng với mẫu số đã được xử lý
    df['Tỷ trọng Năm trước (%)'] = (df['Năm trước'] / divisor_N_1) * 100
    df['Tỷ trọng Năm sau (%)'] = (df['Năm sau'] / divisor_N) * 100
    
    return df

def get_ai_analysis(data_for_ai, client):
    """Gửi dữ liệu phân tích đến Gemini API và nhận nhận xét."""
    try:
        model_name = 'gemini-2.5-flash' 
        prompt = f"""
        Bạn là một chuyên gia phân tích tài chính chuyên nghiệp. Dựa trên các chỉ số tài chính sau, hãy đưa ra một nhận xét khách quan, ngắn gọn (khoảng 3-4 đoạn) về tình hình tài chính của doanh nghiệp. Đánh giá tập trung vào tốc độ tăng trưởng, thay đổi cơ cấu tài sản và khả năng thanh toán hiện hành.
        
        Dữ liệu thô và chỉ số:
        {data_for_ai}
        """

        response = client.models.generate_content(
            model=model_name,
            contents=prompt
        )
        return response.text

    except APIError as e:
        return f"Lỗi gọi Gemini API: Vui lòng kiểm tra Khóa API hoặc giới hạn sử dụng. Chi tiết lỗi: {e}"
    except Exception as e:
        return f"Đã xảy ra lỗi không xác định: {e}"


# =======================================================================
# III. NỘI DUNG CHÍNH (PHÂN TÍCH TÀI CHÍNH)
# =======================================================================

uploaded_file = st.file_uploader(
    "1. Tải file Excel Báo cáo Tài chính (Chỉ tiêu | Năm trước | Năm sau)",
    type=['xlsx', 'xls']
)

if uploaded_file is not None:
    try:
        df_raw = pd.read_excel(uploaded_file)
        
        # Tiền xử lý: Đảm bảo chỉ có 3 cột quan trọng
        df_raw.columns = ['Chỉ tiêu', 'Năm trước', 'Năm sau']
        
        # Xử lý dữ liệu
        df_processed = process_financial_data(df_raw.copy())

        if df_processed is not None:
            
            # --- Chức năng 2 & 3: Hiển thị Kết quả ---
            st.subheader("2. Tốc độ Tăng trưởng & 3. Tỷ trọng Cơ cấu Tài sản")
            st.dataframe(df_processed.style.format({
                'Năm trước': '{:,.0f}',
                'Năm sau': '{:,.0f}',
                'Tốc độ tăng trưởng (%)': '{:.2f}%',
                'Tỷ trọng Năm trước (%)': '{:.2f}%',
                'Tỷ trọng Năm sau (%)': '{:.2f}%'
            }), use_container_width=True)
            
            # --- Chức năng 4: Tính Chỉ số Tài chính ---
            st.subheader("4. Các Chỉ số Tài chính Cơ bản")
            
            # Khởi tạo giá trị mặc định
            thanh_toan_hien_hanh_N = "N/A"
            thanh_toan_hien_hanh_N_1 = "N/A"
            
            try:
                # Lọc giá trị cho Chỉ số Thanh toán Hiện hành
                tsnh_n = df_processed[df_processed['Chỉ tiêu'].str.contains('TÀI SẢN NGẮN HẠN', case=False, na=False)]['Năm sau'].iloc[0]
                tsnh_n_1 = df_processed[df_processed['Chỉ tiêu'].str.contains('TÀI SẢN NGẮN HẠN', case=False, na=False)]['Năm trước'].iloc[0]

                no_ngan_han_N = df_processed[df_processed['Chỉ tiêu'].str.contains('NỢ NGẮN HẠN', case=False, na=False)]['Năm sau'].iloc[0]
                no_ngan_han_N_1 = df_processed[df_processed['Chỉ tiêu'].str.contains('NỢ NGẮN HẠN', case=False, na=False)]['Năm trước'].iloc[0]

                # Tính toán, xử lý lỗi chia cho 0 nếu cần (mặc dù đã xử lý fillna(0) ở trên, vẫn nên kiểm tra)
                if no_ngan_han_N != 0:
                    thanh_toan_hien_hanh_N = tsnh_n / no_ngan_han_N
                
                if no_ngan_han_N_1 != 0:
                    thanh_toan_hien_hanh_N_1 = tsnh_n_1 / no_ngan_han_N_1
                
                # Hiển thị Metric
                col1, col2 = st.columns(2)
                with col1:
                    st.metric(
                        label="Chỉ số Thanh toán Hiện hành (Năm trước)",
                        value=f"{thanh_toan_hien_hanh_N_1:.2f} lần" if isinstance(thanh_toan_hien_hanh_N_1, float) else "Không xác định"
                    )
                with col2:
                    st.metric(
                        label="Chỉ số Thanh toán Hiện hành (Năm sau)",
                        value=f"{thanh_toan_hien_hanh_N:.2f} lần" if isinstance(thanh_toan_hien_hanh_N, float) else "Không xác định",
                        delta=f"{thanh_toan_hien_hanh_N - thanh_toan_hien_hanh_N_1:.2f}" if isinstance(thanh_toan_hien_hanh_N, float) and isinstance(thanh_toan_hien_hanh_N_1, float) else None
                    )
                    
            except IndexError:
                st.warning("Thiếu chỉ tiêu 'TÀI SẢN NGẮN HẠN' hoặc 'NỢ NGẮN HẠN' để tính chỉ số.")
                
            # --- Chức năng 5: Nhận xét AI ---
            st.subheader("5. Nhận xét Tình hình Tài chính (AI)")
            
            # Chuẩn bị dữ liệu để gửi cho AI
            data_for_ai = pd.DataFrame({
                'Chỉ tiêu': [
                    'Toàn bộ Bảng phân tích (dữ liệu thô)', 
                    'Tăng trưởng Tài sản ngắn hạn (%)', 
                    'Thanh toán hiện hành (N-1)', 
                    'Thanh toán hiện hành (N)'
                ],
                'Giá trị': [
                    df_processed.to_markdown(index=False),
                    f"{df_processed[df_processed['Chỉ tiêu'].str.contains('TÀI SẢN NGẮN HẠN', case=False, na=False)]['Tốc độ tăng trưởng (%)'].iloc[0]:.2f}%", 
                    f"{thanh_toan_hien_hanh_N_1}", 
                    f"{thanh_toan_hien_hanh_N}"
                ]
            }).to_markdown(index=False) 

            if st.button("Yêu cầu AI Phân tích"):
                with st.spinner('Đang gửi dữ liệu và chờ Gemini phân tích...'):
                    # Truyền Gemini Client đã khởi tạo vào hàm
                    ai_result = get_ai_analysis(data_for_ai, client) 
                    st.markdown("**Kết quả Phân tích từ Gemini AI:**")
                    st.info(ai_result)

    except ValueError as ve:
        st.error(f"Lỗi cấu trúc dữ liệu: {ve}")
    except Exception as e:
        st.error(f"Có lỗi xảy ra khi đọc hoặc xử lý file: {e}. Vui lòng kiểm tra định dạng file.")

else:
    st.info("Vui lòng tải lên file Excel để bắt đầu phân tích.")

# =======================================================================
# IV. KHUNG CHAT HỎI ĐÁP TÀI CHÍNH (ĐẶT TRONG SIDEBAR)
# =======================================================================

with st.sidebar:
    st.header("💬 Trợ lý Hỏi đáp Tài chính")
    st.caption("Chat với Gemini về mọi chủ đề tài chính.")

    # Hiển thị Lịch sử Chat
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    # Xử lý Đầu vào từ Người dùng
    if prompt := st.chat_input("Hỏi tôi bất cứ điều gì về tài chính...", key="sidebar_chat_input"):
        # 1. Lưu và hiển thị tin nhắn của người dùng
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # 2. Xử lý và hiển thị phản hồi của AI
        with st.chat_message("assistant"):
            message_placeholder = st.empty()
            full_response = ""

            try:
                # Gửi tin nhắn đến Gemini và nhận phản hồi dạng stream
                response = st.session_state.chat_session.send_message(
                    prompt,
                    stream=True  # Bật chế độ stream để hiển thị từng phần
                )

                # Lặp qua các chunk và hiển thị
                for chunk in response:
                    if chunk.text:
                        full_response += chunk.text
                        # Hiển thị từng phần để tạo hiệu ứng đánh máy
                        message_placeholder.markdown(full_response + "▌")
                
                # Hiển thị hoàn chỉnh
                message_placeholder.markdown(full_response)

            except Exception as e:
                error_message = f"Đã xảy ra lỗi khi gọi API Gemini: {e}"
                message_placeholder.error(error_message)
                full_response = error_message
            
        # 3. Lưu tin nhắn cuối cùng của AI vào lịch sử chat
        st.session_state.messages.append({"role": "assistant", "content": full_response})
