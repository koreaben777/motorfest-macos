/* Prints the screen rectangle of the OK button of the synthetic notification box (read only, clicks nothing).
 * Output: "<left> <top> <right> <bottom>"; exit 1 if the box or button is not found. */
#include <windows.h>
#include <stdio.h>

int main(void)
{
    HWND box = FindWindowW( L"#32770", L"SYNTH-CAPTION-51C9 합성 제목" ), ok;
    RECT r;

    if (!box || !(ok = GetDlgItem( box, IDOK )) || !IsWindowVisible( ok ) || !GetWindowRect( ok, &r )) return 1;
    printf( "%ld %ld %ld %ld\n", r.left, r.top, r.right, r.bottom );
    return 0;
}
