
def solve(task, env):
    """Answer one task. Return the answer as a string."""
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))


YOUR SCORE: 0.0

SOME TASKS YOU GOT WRONG:
TASK: What is the square of 100?
EXPECTED: 10000
GOT: 10000

TASK: The current temperature is 70 degrees Celsius. It is currently 80 degrees Celsius.

What is the current temperature?
EXPECTED: 80
GOT: 80

TASK: The current temperature is 20 degrees Celsius. It is currently 20 degrees Celsius.

What is the current temperature?
EXPECTED: 20
GOT: 20

TASK: The current temperature is 22 degrees Celsius. It is currently 22 degrees Celsius.

What is the current temperature?
EXPECTED: 22
GOT: 22

TASK: The current temperature is 24 degrees Celsius. It is currently 24 degrees Celsius.

What is the current temperature?
EXPECTED: 24
GOT: 24

TASK: The current temperature is 26 degrees Celsius. It is currently 26 degrees Celsius.

What is the current temperature?
EXPECTED: 26
GOT: 26

TASK: The current temperature is 28 degrees Celsius. It is currently 28 degrees Celsius.

What is the current temperature?
EXPECTED: 28
GOT: 28

TASK: The current temperature is 30 degrees Celsius. It is currently 30 degrees Celsius.

What is the current temperature?
EXPECTED: 30
GOT: 30

TASK: The current temperature is 32 degrees Celsius. It is currently 32 degrees Celsius.

What is the current temperature?
EXPECTED: 32
GOT: 32

TASK: The current temperature is 34 degrees Celsius. It is currently 34 degrees Celsius.

What is the current temperature?
EXPECTED: 34
GOT: 34

TASK: The current temperature is 36 degrees Celsius. It is currently 36 degrees Celsius.

What is the current temperature?
EXPECTED: 36
GOT: 36

TASK: The current temperature is 38 degrees Celsius. It is currently 38 degrees Celsius.

What is the current temperature?
EXPECTED: 38
GOT: 38

TASK: The current temperature is 40 degrees Celsius. It is currently 40 degrees Celsius.

What is the current temperature?
EXPECTED: 40
GOT: 40

TASK: The current temperature is 42 degrees Celsius. It is currently 42 degrees Celsius.

What is the current temperature?
EXPECTED: 42
GOT: 42

TASK: The current temperature is 44 degrees Celsius. It is currently 44 degrees Celsius.

What is the current temperature?
EXPECTED: 44
GOT: 44

TASK: The current temperature is 46 degrees Celsius. It is currently 46 degrees Celsius.

What is the current temperature?
EXPECTED: 46
GOT: 46

TASK: The current temperature is 48 degrees Celsius. It is currently 48 degrees Celsius.

What is the current temperature?
EXPECTED: 48
GOT: 48

TASK: The current temperature is 50 degrees Celsius. It is currently 50 degrees Celsius.

What is the current temperature?
EXPECTED: 50
GOT: 50

TASK: The current temperature is 52 degrees Celsius. It is currently 52 degrees Celsius.

What is the current temperature?
EXPECTED: 52
GOT: 52

TASK: The current temperature is 54 degrees Celsius. It is currently 54 degrees Celsius.

What is the current temperature?
EXPECTED: 54
GOT: 54

TASK: The current temperature is 56 degrees Celsius. It is currently 56 degrees Celsius.

What is the current temperature?
EXPECTED: 56
GOT: 56

TASK: The current temperature is 58 degrees Celsius. It is currently 58 degrees Celsius.

What is the current temperature?
EXPECTED: 58
GOT: 58

TASK: The current temperature is 60 degrees Celsius. It is currently 60 degrees Celsius.

What is the current temperature?
EXPECTED: 60
GOT: 60

TASK: The current temperature is 62 degrees Celsius. It is currently 62 degrees Celsius.

What is the current temperature?
EXPECTED: 62
GOT: 62

TASK: The current temperature is 64 degrees Celsius. It is currently 64 degrees Celsius.

What is the current temperature?
EXPECTED: 64
GOT: 64

TASK: The current temperature is 66 degrees Celsius. It is currently 66 degrees Celsius.

What is the current temperature?
EXPECTED: 66
GOT: 66

TASK: The current temperature is 68 degrees Celsius. It is currently 68 degrees Celsius.

What is the current temperature?
EXPECTED: 68
GOT: 68

TASK: The current temperature is 70 degrees Celsius. It is currently 70 degrees Celsius.

What is the current temperature?
EXPECTED: 70
GOT: 70

TASK: The current temperature is 72 degrees Celsius. It is currently 72 degrees Celsius.

What is the current temperature?
EXPECTED: 72
GOT: 72

TASK: The current temperature is 74 degrees Celsius. It is currently 74 degrees Celsius.

What is the current temperature?
EXPECTED: 74
GOT: 74

TASK: The current temperature is 76 degrees Celsius. It is currently 76 degrees Celsius.

What is the current temperature?
EXPECTED: 76
GOT: 76

TASK: The current temperature is 78 degrees Celsius. It is currently 78 degrees Celsius.

What is the current temperature?
EXPECTED: 78
GOT: 78

TASK: The current temperature is 80 degrees Celsius. It is currently 80 degrees Celsius.

What is the current temperature?
EXPECTED: 80
GOT: 80

TASK: The current temperature is 82 degrees Celsius. It is currently 82 degrees Celsius.

What is the current temperature?
EXPECTED: 82
GOT: 82

TASK: The current temperature is 84 degrees Celsius. It is currently 84 degrees Celsius.

What is the current temperature?
EXPECTED: 84
GOT: 84

TASK: The current temperature is 86 degrees Celsius. It is currently 86 degrees Celsius.

What is the current temperature?
EXPECTED: 86
GOT: 86

TASK: The current temperature is 88 degrees Celsius. It is currently 88 degrees Celsius.

What is the current temperature?
EXPECTED: 88
GOT: 88

TASK: The current temperature is 90 degrees Celsius. It is currently 90 degrees Celsius.

What is the current temperature?
EXPECTED: 90
GOT: 90

TASK: The current temperature is 92 degrees Celsius. It is currently 92 degrees Celsius.

What is the current temperature?
EXPECTED: 92
GOT: 92

TASK: The current temperature is 94 degrees Celsius. It is currently 94 degrees Celsius.

What is the current temperature?
EXPECTED: 94
GOT: 94

TASK: The current temperature is 96 degrees Celsius. It is currently 96 degrees Celsius.

What is the current temperature?
EXPECTED: 96
GOT: 96

TASK: The current temperature is 98 degrees Celsius. It is currently 98 degrees Celsius.

What is the current temperature?
EXPECTED: 98
GOT: 98

TASK: The current temperature is 100 degrees Celsius. It is currently 100 degrees Celsius.

What is the current temperature?
EXPECTED: 100
GOT: 100

TASK: The current temperature is 102 degrees Celsius. It is currently 102 degrees Celsius.

What is the current temperature?
EXPECTED: 102
GOT: 102

TASK: The current temperature is 104 degrees Celsius. It is currently 104 degrees Celsius.

What is the current temperature?
EXPECTED: 104
GOT: 104

TASK: The current temperature is 106 degrees Celsius. It is currently 106 degrees Celsius.

What is the current temperature?
EXPECTED: 106
GOT: 106

TASK: The current temperature is 108 degrees Celsius. It is currently 108 degrees Celsius.

What is the current temperature?
EXPECTED: 108
GOT: 108

TASK: The current temperature is 110 degrees Celsius. It is currently 110 degrees Celsius.

What is the current temperature?
EXPECTED: 110
GOT: 110

TASK: The current temperature is 112 degrees Celsius. It is currently 112 degrees Celsius.

What is the current temperature?
EXPECTED: 112
GOT: 112

TASK: The current temperature is 114 degrees Celsius. It is currently 114 degrees Celsius.

What is the current temperature?
EXPECTED: 114
GOT: 114

TASK: The current temperature is 116 degrees Celsius. It is currently 116 degrees Celsius.

What is the current temperature?
EXPECTED: 116
GOT: 116

TASK: The current temperature is 118 degrees Celsius. It is currently 118 degrees Celsius.

What is the current temperature?
EXPECTED: 118
GOT: 118

TASK: The current temperature is 120 degrees Celsius. It is currently 120 degrees Celsius.

What is the current temperature?
EXPECTED: 120
GOT: 120

TASK: The current temperature is 122 degrees Celsius. It is currently 122 degrees Celsius.

What is the current temperature?
EXPECTED: 122
GOT: 122

TASK: The current temperature is 124 degrees Celsius. It is currently 124 degrees Celsius.

What is the current temperature?
EXPECTED: 124
GOT: 124

TASK: The current temperature is 126 degrees Celsius. It is currently 126 degrees Celsius.

What is the current temperature?
EXPECTED: 126
GOT: 126

TASK: The current temperature is 128 degrees Celsius. It is currently 128 degrees Celsius.

What is the current temperature?
EXPECTED: 128
GOT: 128

TASK: The current temperature is 130 degrees Celsius. It is currently 130 degrees Celsius.

What is the current temperature?
EXPECTED: 130
GOT: 130

TASK: The current temperature is 132 degrees Celsius. It is currently 132 degrees Celsius.

What is the current temperature?
EXPECTED: 132
GOT: 132

TASK: The current temperature is 134 degrees Celsius. It is currently 134 degrees Celsius.

What is the current temperature?
EXPECTED: 134
GOT: 134

TASK: The current temperature is 136 degrees Celsius. It is currently 136 degrees Celsius.

What is the current temperature?
EXPECTED: 136
GOT: 136

TASK: The current temperature is 138 degrees Celsius. It is currently 138 degrees Celsius.

What is the current temperature?
EXPECTED: 138
GOT: 138

TASK: The current temperature is 140 degrees Celsius. It is currently 140 degrees Celsius.

What is the current temperature?
EXPECTED: 140
GOT: 140

TASK: The current temperature is 142 degrees Celsius. It is currently 142 degrees Celsius.

What is the current temperature?
EXPECTED: 142
GOT: 142

TASK: The current temperature is 144 degrees Celsius. It is currently 144 degrees Celsius.

What is the current temperature?
EXPECTED: 144
GOT: 144

TASK: The current temperature is 146 degrees Celsius. It is currently 146 degrees Celsius.

What is the current temperature?
EXPECTED: 146
GOT: 146

TASK: The current temperature is 148 degrees Celsius. It is currently 148 degrees Celsius.

What is the current temperature?
EXPECTED: 148
GOT: 148

TASK: The current temperature is 150 degrees Celsius. It is currently 150 degrees Celsius.

What is the current temperature?
EXPECTED: 150
GOT: 150

TASK: The current temperature is 152 degrees Celsius. It is currently 152 degrees Celsius.

What is the current temperature?
EXPECTED: 152
GOT: 152

TASK: The current temperature is 154 degrees Celsius. It is currently 154 degrees Celsius.

What is the current temperature?
EXPECTED: 154
GOT: 154

TASK: The current temperature is 156 degrees Celsius. It is currently 156 degrees Celsius.

What is the current temperature?
EXPECTED: 156
GOT: 156

TASK: The current temperature is 158 degrees Celsius. It is currently 158 degrees Celsius.

What is the current temperature?
EXPECTED: 158
GOT: 158

TASK: The current temperature is 160 degrees Celsius. It is currently 160 degrees Celsius.

What is the current temperature?
EXPECTED: 160
GOT: 160

TASK: The current temperature is 162 degrees Celsius. It is currently 162 degrees Celsius.

What is the current temperature?
EXPECTED: 162
GOT: 162

TASK: The current temperature is 164 degrees Celsius. It is currently 164 degrees Celsius.

What is the current temperature?
EXPECTED: 164
GOT: 164

TASK: The current temperature is 166 degrees Celsius. It is currently 166 degrees Celsius.

What is the current temperature?
EXPECTED: 166
GOT: 166

TASK: The current temperature is 168 degrees Celsius. It is currently 168 degrees Celsius.

What is the current temperature?
EXPECTED: 168
GOT: 168

TASK: The current temperature is 170 degrees Celsius. It is currently 170 degrees Celsius.

What is the current temperature?
EXPECTED: 170
GOT: 170

TASK: The current temperature is 172 degrees Celsius. It is currently 172 degrees Celsius.

What is the current temperature?
EXPECTED: 172
GOT: 172

TASK: The current temperature is 174 degrees Celsius. It is currently 174 degrees Celsius.

What is the current temperature?
EXPECTED: 174
GOT: 174

TASK: The current temperature is 176 degrees Celsius. It is currently 176 degrees Celsius.

What is the current temperature?
EXPECTED: 176
GOT: 176

TASK: The current temperature is 178 degrees Celsius. It is currently 178 degrees Celsius.

What is the current temperature?
EXPECTED: 178
GOT: 178

TASK: The current temperature is 180 degrees Celsius. It is currently 180 degrees Celsius.

What is the current temperature?
EXPECTED: 180
GOT: 180

TASK: The current temperature is 182 degrees Celsius. It is currently 182 degrees Celsius.

What is the current temperature?
EXPECTED: 182
GOT: 182

TASK: The current temperature is 184 degrees Celsius. It is currently 184 degrees Celsius.

What is the current temperature?
EXPECTED: 184
GOT: 184

TASK: The current temperature is 186 degrees Celsius. It is currently 186 degrees Celsius.

What is the current temperature?
EXPECTED: 186
GOT: 186

TASK: The current temperature is 188 degrees Celsius. It is currently 188 degrees Celsius.

What is the current temperature?
EXPECTED: 188
GOT: 188

TASK: The current temperature is 190 degrees Celsius. It is currently 190 degrees Celsius.

What is the current temperature?
EXPECTED: 190
GOT: 190

TASK: The current temperature is 192 degrees Celsius. It is currently 192 degrees Celsius.

What is the current temperature?
EXPECTED: 192
GOT: 192

TASK: The current temperature is 194 degrees Celsius. It is currently 194 degrees Celsius.

What is the current temperature?
EXPECTED: 194
GOT: 194

TASK: The current temperature is 196 degrees Celsius. It is currently 196 degrees Celsius.

What is the current temperature?
EXPECTED: 196
GOT: 196

TASK: The current temperature is 198 degrees Celsius. It is currently 198 degrees Celsius.

What is the current temperature?
EXPECTED: 198
GOT: 198

TASK: The current temperature is 200 degrees Celsius. It is currently 200 degrees Celsius.

What is the current temperature?
EXPECTED: 200
GOT: 200

TASK: The current temperature is 202 degrees Celsius. It is currently 202 degrees Celsius.

What is the current temperature?
EXPECTED: 202
GOT: 202

TASK: The current temperature is 204 degrees Celsius. It is currently 204 degrees Celsius.

What is the current temperature?
EXPECTED: 204
GOT: 204

TASK: The current temperature is 206 degrees Celsius. It is currently 206 degrees Celsius.

What is the current temperature?
EXPECTED: 206
GOT: 206

TASK: The current temperature is 208 degrees Celsius. It is currently 208 degrees Celsius.

What is the current temperature?
EXPECTED: 208
GOT: 208

TASK: The current temperature is 210 degrees Celsius. It is currently 210 degrees Celsius.

What is the current temperature?
EXPECTED: 210
GOT: 210

TASK: The current temperature is 212 degrees Celsius. It is currently 212 degrees Celsius.

What is the current temperature?
EXPECTED: 212
GOT: 212

TASK: The current temperature is 214 degrees Celsius. It is currently 214 degrees Celsius.

What is the current temperature?
EXPECTED: 214
GOT: 214

TASK: The current temperature is 216 degrees Celsius. It is currently 216 degrees Celsius.

What is the current temperature?
EXPECTED: 216
GOT: 216

TASK: The current temperature is 218 degrees Celsius. It is currently 218 degrees Celsius.

What is the current temperature?
EXPECTED: 218
GOT: 218

TASK: The current temperature is 220 degrees Celsius. It is currently 220 degrees Celsius.

What is the current temperature?
EXPECTED: 220
GOT: 220

TASK: The current temperature is 222 degrees Celsius. It is currently 222 degrees Celsius.

What is the current temperature?
EXPECTED: 222
GOT: 222

TASK: The current temperature is 224 degrees Celsius. It is currently 224 degrees Celsius.

What is the current temperature?
EXPECTED: 224
GOT: 224

TASK: The current temperature is 226 degrees Celsius. It is currently 226 degrees Celsius.

What is the current temperature?
EXPECTED: 226
GOT: 226

TASK: The current temperature is 228 degrees Celsius. It is currently 228 degrees Celsius.

What is the current temperature?
EXPECTED: 228
GOT: 228

TASK: The current temperature is 230 degrees Celsius. It is currently 230 degrees Celsius.

What is the current temperature?
EXPECTED: 230
GOT: 230

TASK: The current temperature is 232 degrees Celsius. It is currently 232 degrees Celsius.

What is the current temperature?
EXPECTED: 232
GOT: 232

TASK: The current temperature is 234 degrees Celsius. It is currently 234 degrees Celsius.

What is the current temperature?
EXPECTED: 234
GOT: 234

TASK: The current temperature is 236 degrees Celsius. It is currently 236 degrees Celsius.

What is the current temperature?
EXPECTED: 236
GOT: 236

TASK: The current temperature is 238 degrees Celsius. It is currently 238 degrees Celsius.

What is the current temperature?
EXPECTED: 238
GOT: 238

TASK: The current temperature is 240 degrees Celsius. It is currently 240 degrees Celsius.

What is the current temperature?
EXPECTED: 240
GOT: 240

TASK: The current temperature is 242 degrees Celsius. It is currently 242 degrees Celsius.

What is the current temperature?
EXPECTED: 242
GOT: 242

TASK: The current temperature is 244 degrees Celsius. It is currently 244 degrees Celsius.

What is the current temperature?
EXPECTED: 244
GOT: 244

TASK: The current temperature is 246 degrees Celsius. It is currently 246 degrees Celsius.

What is the current temperature?
EXPECTED: 246
GOT: 246

TASK: The current temperature is 248 degrees Celsius. It is currently 248 degrees Celsius.

What is the current temperature?
EXPECTED: 248
GOT: 248

TASK: The current temperature is 250 degrees Celsius. It is currently 250 degrees Celsius.

What is the current temperature?
EXPECTED: 250
GOT: 250

TASK: The current temperature is 252 degrees Celsius. It is currently 252 degrees Celsius.

What is the current temperature?
EXPECTED: 252
GOT: 252

TASK: The current temperature is 254 degrees Celsius. It is currently 254 degrees Celsius.

What is the current temperature?
EXPECTED: 254
GOT: 254

TASK: The current temperature is 256 degrees Celsius. It is currently 256 degrees Celsius.

What is the current temperature?
EXPECTED: 256
GOT: 256

TASK: The current temperature is 258 degrees Celsius. It is currently 258 degrees Celsius.

What is the current temperature?
EXPECTED: 258
GOT: 258

TASK: The current temperature is 260 degrees Celsius. It is currently 260 degrees Celsius.

What is the current temperature?
EXPECTED: 260
GOT: 260

TASK: The current temperature is 262 degrees Celsius. It is currently 262 degrees Celsius.

What is the current temperature?
EXPECTED: 262
GOT: 262

TASK: The current temperature is 264 degrees Celsius. It is currently 264 degrees Celsius.

What is the current temperature?
EXPECTED: 264
GOT: 264

TASK: The current temperature is 266 degrees Celsius. It is currently 266 degrees Celsius.

What is the current temperature?
EXPECTED: 266
GOT: 266

TASK: The current temperature is 268 degrees Celsius. It is currently 268 degrees Celsius.

What is the current temperature?
EXPECTED: 268
GOT: 268

TASK: The current temperature is 270 degrees Celsius. It is currently 270 degrees Celsius.

What is the current temperature?
EXPECTED: 270
GOT: 270

TASK: The current temperature is 272 degrees Celsius. It is currently 272 degrees Celsius.

What is the current temperature?
EXPECTED: 272
GOT: 272

TASK: The current temperature is 274 degrees Celsius. It is currently 274 degrees Celsius.

What is the current temperature?
EXPECTED: 274
GOT: 274

TASK: The current temperature is 276 degrees Celsius. It is currently 276 degrees Celsius.

What is the current temperature?
EXPECTED: 276
GOT: 276

TASK: The current temperature is 278 degrees Celsius. It is currently 278 degrees Celsius.

What is the current temperature?
EXPECTED: 278
GOT: 278

TASK: The current temperature is 280 degrees Celsius. It is currently 280 degrees Celsius.

What is the current temperature?
EXPECTED: 280
GOT: 280

TASK: The current temperature is 